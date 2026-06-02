from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import delete, exists, select, text
from sqlalchemy.orm import Session

from app.components.categorization.embedding import (
    CrossEncoderService,
    EmbeddingService,
    get_cross_encoder_service,
    get_embedding_service,
)
from app.config import get_settings
from app.components.categorization.models import (
    Category,
    CategoryEmbedding,
    FoodCategoryAssignment,
)
from app.components.categorization.prototypes import generate_prototypes
from app.components.categorization.tree import (
    CategoryNode,
    build_forest,
    detect_cycle,
    path_to_root,
)
from app.database import _session_factory
from app.shared.auth import AuthContext
from app.shared.exceptions import (
    ConflictError,
    ResourceNotFoundError,
    ValidationFailedError,
)
from app.shared.uuid7 import uuid7

logger = logging.getLogger(__name__)

# Reserved index for the bare-name embedding. Every category has this
# row from creation; LLM-generated prototype foods occupy indices 1..N.
NAME_PROTOTYPE_INDEX = 0


def _build_rerank_document(category_name: str, prototypes: list[str]) -> str:
    """Compose the document-side text the cross-encoder scores against.

    Returns the bare category name. Live experimentation showed that
    ``bge-reranker-base`` produces much wider score spreads when given
    just the abstract category label (e.g. ``"meat"``) than when given
    a comma-separated prototype list (e.g.
    ``"meat: chicken breast, beef steak, ..."``); the list dilutes the
    semantic signal across many tokens whereas the bare noun lets the
    cross-encoder reason about subsumption directly (``"is quail a
    meat?"``). Prototypes still pay their way at the bi-encoder
    shortlist stage — they just don't help the joint-encoding model.

    The ``prototypes`` argument is accepted but currently unused; it
    stays in the signature so a future change can swap formats without
    a call-site update.
    """
    del prototypes  # accepted for forward compatibility; see docstring
    return category_name


class CategorizationService:
    """CRUD + suggestion logic for category taxonomies.

    Suggestion mechanism choice (embedding-similarity vs. LLM prompt) is
    still an open experiment per the spec. The service exposes an
    embedding-similarity implementation by default and leaves the LLM path
    unimplemented so the dependency (Ollama) doesn't need to be wired for
    a working build. When the experiment is resolved, swap the body of
    ``suggest`` to whichever strategy wins.
    """

    def __init__(
        self,
        embedding_service: EmbeddingService | None = None,
        cross_encoder_service: CrossEncoderService | None = None,
    ) -> None:
        self._embedding_service = embedding_service or get_embedding_service()
        self._cross_encoder_service = (
            cross_encoder_service or get_cross_encoder_service()
        )

    # ----- CRUD -----

    def create_category(
        self,
        db: Session,
        actor: AuthContext,
        *,
        name: str,
        parent_category_id: UUID | None,
    ) -> Category:
        if parent_category_id is not None:
            parent = db.get(Category, parent_category_id)
            if parent is None or parent.family_id != actor.family_id:
                raise ResourceNotFoundError("Parent category not found")

        existing = db.scalar(
            select(Category).where(
                Category.family_id == actor.family_id,
                Category.parent_category_id == parent_category_id,
                Category.name == name,
            )
        )
        if existing is not None:
            raise ConflictError("Sibling category with this name already exists")

        category = Category(
            id=uuid7(),
            family_id=actor.family_id,
            name=name,
            parent_category_id=parent_category_id,
        )
        db.add(category)
        db.flush()
        self._upsert_embedding(db, category)
        return category

    def list_forest(self, db: Session, actor: AuthContext) -> list[CategoryNode]:
        rows = db.execute(
            select(Category.id, Category.parent_category_id, Category.name).where(
                Category.family_id == actor.family_id
            )
        ).all()
        return build_forest([(r.id, r.parent_category_id, r.name) for r in rows])

    def update_category(
        self,
        db: Session,
        actor: AuthContext,
        category_id: UUID,
        *,
        name: str | None = None,
        parent_category_id: UUID | None = None,
    ) -> Category:
        category = self._get_in_family(db, actor, category_id)

        if parent_category_id is not None:
            if parent_category_id == category_id:
                raise ValidationFailedError("A category cannot be its own parent")
            new_parent = db.get(Category, parent_category_id)
            if new_parent is None or new_parent.family_id != actor.family_id:
                raise ResourceNotFoundError("Parent category not found")
            rows = db.execute(
                select(Category.id, Category.parent_category_id, Category.name).where(
                    Category.family_id == actor.family_id
                )
            ).all()
            flat = [(r.id, r.parent_category_id, r.name) for r in rows]
            if detect_cycle(flat, moving_id=category_id, new_parent_id=parent_category_id):
                raise ValidationFailedError("Reparenting would create a cycle")
            category.parent_category_id = parent_category_id

        name_changed = name is not None and name != category.name
        if name is not None:
            category.name = name

        db.flush()
        if name_changed:
            self._upsert_embedding(db, category)
        return category

    def delete_category(
        self, db: Session, actor: AuthContext, category_id: UUID
    ) -> None:
        actor.require_management()
        category = self._get_in_family(db, actor, category_id)
        db.delete(category)  # CASCADE removes children and embeddings
        db.flush()

    # ----- food ↔ category -----

    def assign_food_to_category(
        self,
        db: Session,
        actor: AuthContext,
        *,
        food_type_id: UUID,
        category_id: UUID,
    ) -> FoodCategoryAssignment:
        self._get_in_family(db, actor, category_id)
        assignment = db.get(FoodCategoryAssignment, (food_type_id, actor.family_id))
        if assignment is None:
            assignment = FoodCategoryAssignment(
                food_type_id=food_type_id,
                family_id=actor.family_id,
                category_id=category_id,
            )
            db.add(assignment)
        else:
            assignment.category_id = category_id
        db.flush()
        return assignment

    def list_foods_in_category(
        self, db: Session, actor: AuthContext, category_id: UUID
    ) -> list[UUID]:
        """Return food_type ids assigned to ``category_id`` *or any of its
        descendants*. A steak assigned to Beef is returned when listing
        the Meat parent — the hierarchy is the whole point of nesting
        categories. Direct-match-only would defeat that.
        """
        self._get_in_family(db, actor, category_id)
        subtree = self.subtree_category_ids(db, actor, category_id)
        rows = db.scalars(
            select(FoodCategoryAssignment.food_type_id).where(
                FoodCategoryAssignment.family_id == actor.family_id,
                FoodCategoryAssignment.category_id.in_(subtree),
            )
        ).all()
        # Dedupe — a food is assigned to one category per family, but the
        # IN clause could in principle yield duplicates across schemas.
        return list(dict.fromkeys(rows))

    def subtree_category_ids(
        self, db: Session, actor: AuthContext, root_id: UUID
    ) -> list[UUID]:
        """Return ``root_id`` plus every descendant category id in the
        active family. Public so the Inventory and Recipe Management
        components can scope category-based queries to a subtree without
        each redoing the tree walk.
        """
        from app.components.categorization.tree import descendants_of

        all_rows = db.execute(
            select(Category.id, Category.parent_category_id, Category.name).where(
                Category.family_id == actor.family_id
            )
        ).all()
        flat = [(r.id, r.parent_category_id, r.name) for r in all_rows]
        return list(descendants_of(flat, root_id))

    def ancestor_category_ids(
        self, db: Session, actor: AuthContext, leaf_id: UUID
    ) -> tuple[UUID, ...]:
        """Return ``leaf_id`` and every parent up to the root, in
        leaf-to-root order. Used by Recipe Management so an ingredient
        assigned to Beef contributes to a Meat constraint.
        """
        from app.components.categorization.tree import ancestors_of

        all_rows = db.execute(
            select(Category.id, Category.parent_category_id, Category.name).where(
                Category.family_id == actor.family_id
            )
        ).all()
        flat = [(r.id, r.parent_category_id, r.name) for r in all_rows]
        return ancestors_of(flat, leaf_id)

    def get_category_for_food(
        self, db: Session, actor: AuthContext, food_type_id: UUID
    ) -> Category | None:
        assignment = db.get(FoodCategoryAssignment, (food_type_id, actor.family_id))
        if assignment is None:
            return None
        return db.get(Category, assignment.category_id)

    # ----- suggestions -----

    def suggest(
        self,
        db: Session,
        actor: AuthContext,
        *,
        food_name: str,
        top_k: int = 3,
    ) -> list[dict]:
        """Rank the family's categories against ``food_name``.

        Two-stage retrieval:

        1. **Bi-encoder shortlist.** Each category has N+1 prototype
           vectors (index 0 is the bare name, 1..N are LLM-generated
           example foods). The category's bi-encoder score is the best
           — smallest cosine distance — of its prototypes,
           ``MaxSim``-style. We take the top
           ``category_rerank_shortlist`` (default 10) candidates.
        2. **Cross-encoder rerank.** Each shortlisted category is
           scored jointly with the query by ``bge-reranker-base``,
           producing a sigmoided ``[0, 1]`` relevance. This catches
           subsumption ("quail ∈ meat") and cross-lingual cases
           ("перепел" → "meat") that the bi-encoder gets wrong because
           it can only compare independent vectors.

        Final results are filtered by ``category_rerank_min_confidence``
        and truncated to ``top_k``. When ``category_rerank_shortlist``
        is 0 the rerank stage is skipped and the bi-encoder confidence
        is filtered by ``category_suggestion_min_confidence`` — the
        legacy single-stage behaviour, retained for environments where
        the cross-encoder can't load.
        """
        try:
            self._backfill_missing_embeddings(db, actor.family_id)
            query_embedding = self._embedding_service.embed(food_name)
        except Exception:  # pragma: no cover - heavy dep not available
            return []

        settings = get_settings()
        shortlist_n = max(top_k, settings.category_rerank_shortlist)
        bi_min_confidence = settings.category_suggestion_min_confidence

        # Tree-aware shortlist: each category's score is the best
        # cosine distance over its own prototypes *and* every
        # descendant's prototypes. A leaf still wins on its own
        # prototypes; an internal node (``Meat``) wins when one of its
        # descendants (``Meat > Poultry > Chicken``) has a close
        # match — so the user can assign the food to the appropriate
        # level of the taxonomy. Implemented via a recursive CTE that
        # maps each category to itself and all of its ancestors; the
        # GROUP BY then aggregates by ancestor.
        #
        # ``q_literal`` is the embedding serialised as a pgvector
        # literal so the bound parameter casts cleanly under any
        # psycopg adapter configuration.
        q_literal = "[" + ",".join(repr(float(v)) for v in query_embedding) + "]"
        shortlist_rows = db.execute(
            text(
                """
                WITH RECURSIVE ancestry(descendant_id, ancestor_id) AS (
                    SELECT c.id, c.id
                    FROM categories.categories c
                    WHERE c.family_id = :fam
                    UNION ALL
                    SELECT a.descendant_id, parent.parent_category_id
                    FROM ancestry a
                    JOIN categories.categories parent
                      ON parent.id = a.ancestor_id
                    WHERE parent.parent_category_id IS NOT NULL
                )
                SELECT c.id            AS id,
                       c.name          AS name,
                       c.parent_category_id AS parent_category_id,
                       MIN(ce.embedding <=> CAST(:q AS vector)) AS best_distance
                FROM ancestry a
                JOIN categories.category_embeddings ce
                  ON ce.category_id = a.descendant_id
                JOIN categories.categories c ON c.id = a.ancestor_id
                WHERE c.family_id = :fam
                GROUP BY c.id, c.name, c.parent_category_id
                ORDER BY best_distance ASC
                LIMIT :n
                """
            ),
            {"fam": str(actor.family_id), "q": q_literal, "n": shortlist_n},
        ).all()
        # Bi-encoder noise floor: drop categories the cosine similarity
        # already rejects, regardless of whether reranking is enabled.
        # The cross-encoder's score distribution for ``bge-reranker-
        # base`` is narrow on this domain (true positives ~0.65,
        # spurious matches ~0.55–0.70), so its threshold alone is too
        # leaky. The bi-encoder is genuinely good at "this isn't even
        # close" — let it gate, then the cross-encoder re-orders the
        # survivors.
        shortlist_rows = [
            row
            for row in shortlist_rows
            if max(0.0, 1.0 - float(row.best_distance)) >= bi_min_confidence
        ]
        if not shortlist_rows:
            return []

        all_rows = db.execute(
            select(Category.id, Category.parent_category_id, Category.name).where(
                Category.family_id == actor.family_id
            )
        ).all()
        flat = [(r.id, r.parent_category_id, r.name) for r in all_rows]

        # --- Stage 2: cross-encoder rerank (or fall back to bi-encoder
        # if reranking is disabled / unavailable).
        if settings.category_rerank_shortlist > 0:
            rerank = self._rerank(db, shortlist_rows, food_name=food_name)
        else:
            rerank = None

        if rerank is not None:
            scored = list(zip(shortlist_rows, rerank, strict=True))
            scored.sort(key=lambda x: x[1], reverse=True)
            min_confidence = settings.category_rerank_min_confidence
            scores_iter = ((row, score) for row, score in scored)
        else:
            min_confidence = bi_min_confidence
            scores_iter = (
                (row, max(0.0, 1.0 - float(row.best_distance)))
                for row in shortlist_rows
            )

        results: list[dict] = []
        for row, confidence in scores_iter:
            if confidence < min_confidence:
                continue
            path = path_to_root(flat, row.id)
            results.append(
                {
                    "category_id": row.id,
                    "name": row.name,
                    "path": " > ".join(path),
                    "confidence": float(confidence),
                }
            )
            if len(results) >= top_k:
                break
        return results

    def _rerank(
        self,
        db: Session,
        shortlist_rows,  # noqa: ANN001
        *,
        food_name: str,
    ) -> list[float] | None:
        """Score each shortlisted category against ``food_name`` with the
        cross-encoder.

        The document side is the category's bare name joined with up
        to ``rerank_proto_chars`` characters of its prototype texts —
        gives the cross-encoder evidence beyond the abstract category
        label without exploding the input length. Returns ``None`` if
        the cross-encoder fails to load (graceful degrade to
        bi-encoder ordering).
        """
        shortlist_ids = [row.id for row in shortlist_rows]
        if not shortlist_ids:
            return []

        proto_rows = db.execute(
            select(
                CategoryEmbedding.category_id,
                CategoryEmbedding.prototype_index,
                CategoryEmbedding.source_text,
            )
            .where(CategoryEmbedding.category_id.in_(shortlist_ids))
            .order_by(
                CategoryEmbedding.category_id, CategoryEmbedding.prototype_index
            )
        ).all()
        protos_by_cat: dict = {}
        for r in proto_rows:
            protos_by_cat.setdefault(r.category_id, []).append(r.source_text)

        pairs = [
            (food_name, _build_rerank_document(row.name, protos_by_cat.get(row.id, [])))
            for row in shortlist_rows
        ]
        try:
            return self._cross_encoder_service.score(pairs)
        except Exception:  # pragma: no cover - heavy dep not available
            logger.warning(
                "Cross-encoder unavailable; falling back to bi-encoder ordering",
                exc_info=True,
            )
            return None

    # ----- internal -----

    def _get_in_family(
        self, db: Session, actor: AuthContext, category_id: UUID
    ) -> Category:
        category = db.get(Category, category_id)
        if category is None or category.family_id != actor.family_id:
            raise ResourceNotFoundError("Category not found")
        return category

    def _upsert_embedding(self, db: Session, category: Category) -> None:
        """Compute and upsert the index-0 (name-only) embedding row.

        Called on category create and on rename. Index 0 is the
        always-present anchor; the LLM-generated prototype rows
        (indices 1..N) are populated asynchronously by
        ``enrich_category_prototypes`` after the response returns.
        Embedding failures (heavy backend unavailable) are swallowed so
        the primary write still succeeds; ``suggest`` simply omits the
        category until the next backfill pass.

        On rename the existing prototype rows are dropped — the
        prototypes were generated from the *old* name and don't
        necessarily describe the new category. The async enrichment
        path will regenerate them.
        """
        try:
            vec = self._embedding_service.embed(category.name)
        except Exception:  # pragma: no cover - heavy dep not available
            return
        model_name = get_settings().embedding_model_name
        existing = db.get(
            CategoryEmbedding, (category.id, NAME_PROTOTYPE_INDEX)
        )
        if existing is None:
            db.add(
                CategoryEmbedding(
                    category_id=category.id,
                    prototype_index=NAME_PROTOTYPE_INDEX,
                    source_text=category.name,
                    embedding=vec,
                    model_name=model_name,
                )
            )
        else:
            existing.source_text = category.name
            existing.embedding = vec
            existing.model_name = model_name
        # Stale prototypes (from a previous name) are dropped; the
        # background task regenerates them against the current name.
        db.execute(
            delete(CategoryEmbedding).where(
                CategoryEmbedding.category_id == category.id,
                CategoryEmbedding.prototype_index != NAME_PROTOTYPE_INDEX,
            )
        )
        db.flush()

    def categories_missing_prototypes(
        self, db: Session, family_id: UUID
    ) -> list[tuple[UUID, str]]:
        """Return ``(id, name)`` for family categories that have only the
        index-0 name row and no LLM-generated prototypes yet.

        Used by the suggest endpoint to opportunistically kick off
        background enrichment for categories that pre-date the
        prototype mechanism. Bounded enqueue happens in the router; the
        service just identifies the work.
        """
        has_prototype = (
            select(CategoryEmbedding.category_id)
            .where(CategoryEmbedding.prototype_index != NAME_PROTOTYPE_INDEX)
            .scalar_subquery()
        )
        rows = db.execute(
            select(Category.id, Category.name).where(
                Category.family_id == family_id,
                Category.id.notin_(has_prototype),
            )
        ).all()
        return [(row.id, row.name) for row in rows]

    def enrich_category_prototypes(
        self, category_id: UUID, category_name: str
    ) -> None:
        """LLM-driven prototype generation.

        Intended to be scheduled via FastAPI ``BackgroundTasks`` from
        the category create/rename routers — it opens its own DB
        session (the request's session is already closed by the time
        the task fires). Writes rows 1..N into
        ``category_embeddings``; the index-0 name row was already
        written synchronously by ``_upsert_embedding``.

        Best-effort: any failure (Ollama down, embedding model
        unloadable, transaction conflict) is logged and swallowed.
        The category keeps its index-0 anchor and the suggester still
        works, just without the prototype boost.
        """
        result = generate_prototypes(category_name)
        if not result.examples:
            return
        try:
            vectors = self._embedding_service.embed_many(result.examples)
        except Exception:  # pragma: no cover - heavy dep not available
            logger.warning(
                "Embedding backend failed while enriching category %s; "
                "prototypes skipped",
                category_id,
            )
            return

        model_name = get_settings().embedding_model_name
        session_factory = _session_factory()
        session = session_factory()
        try:
            # Defensive: drop any leftover prototype rows for this
            # category (e.g. from a previous enrichment whose
            # transaction half-committed) before writing the fresh set.
            session.execute(
                delete(CategoryEmbedding).where(
                    CategoryEmbedding.category_id == category_id,
                    CategoryEmbedding.prototype_index != NAME_PROTOTYPE_INDEX,
                )
            )
            for offset, (text, vec) in enumerate(
                zip(result.examples, vectors, strict=True), start=1
            ):
                session.add(
                    CategoryEmbedding(
                        category_id=category_id,
                        prototype_index=offset,
                        source_text=text,
                        embedding=vec,
                        model_name=model_name,
                    )
                )
            session.commit()
        except Exception:  # pragma: no cover - DB hiccup
            session.rollback()
            logger.exception(
                "Failed to persist prototypes for category %s", category_id
            )
        finally:
            session.close()

    def _backfill_missing_embeddings(
        self, db: Session, family_id: UUID
    ) -> None:
        """Populate the index-0 name vector for any family categories
        whose row is missing or stale (generated by a different model
        than the one currently configured).

        Categories created before embeddings were wired up have no
        ``category_embeddings`` row at all; rows from a previous
        ``embedding_model_name`` need re-encoding because cosine
        distances are only meaningful within a single model's vector
        space. Prototype rows (indices > 0) under a stale model are
        wiped — they need an LLM round-trip to regenerate, which we
        don't do on the hot suggest path.
        """
        model_name = get_settings().embedding_model_name

        # 1. Find categories that don't have a *current-model* index-0
        #    row — covers both the "missing" and "stale model" cases in
        #    a single NOT EXISTS. (Earlier shape used an OUTER JOIN +
        #    correlated EXISTS, which auto-correlated badly and
        #    produced a subquery with no FROM clause.)
        stale_name = db.scalars(
            select(Category).where(
                Category.family_id == family_id,
                ~exists().where(
                    CategoryEmbedding.category_id == Category.id,
                    CategoryEmbedding.prototype_index == NAME_PROTOTYPE_INDEX,
                    CategoryEmbedding.model_name == model_name,
                ),
            )
        ).all()

        if stale_name:
            vectors = self._embedding_service.embed_many(
                [c.name for c in stale_name]
            )
            for cat, vec in zip(stale_name, vectors, strict=True):
                existing = db.get(
                    CategoryEmbedding, (cat.id, NAME_PROTOTYPE_INDEX)
                )
                if existing is None:
                    db.add(
                        CategoryEmbedding(
                            category_id=cat.id,
                            prototype_index=NAME_PROTOTYPE_INDEX,
                            source_text=cat.name,
                            embedding=vec,
                            model_name=model_name,
                        )
                    )
                else:
                    existing.source_text = cat.name
                    existing.embedding = vec
                    existing.model_name = model_name

        # 2. Drop prototype rows tied to the wrong model — they'll be
        # regenerated on the next category save / explicit enrichment.
        db.execute(
            delete(CategoryEmbedding).where(
                CategoryEmbedding.prototype_index != NAME_PROTOTYPE_INDEX,
                CategoryEmbedding.model_name != model_name,
                CategoryEmbedding.category_id.in_(
                    select(Category.id).where(Category.family_id == family_id)
                ),
            )
        )
        db.flush()
