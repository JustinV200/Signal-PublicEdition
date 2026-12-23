-- 0010: readable reasoning per thesis (D81). catalyst, why, risks, exit_plan, sizing: the
-- decider's short plain fields ('' when it gave none, and on rows from before this migration
-- until `trading-desk backfill-reasoning` fills them). review_note: the day reviewer's
-- verdict reason for the approved order ('' on older rows). reasoning_by: who wrote the five
-- fields: 'decider' (at trade time), 'summarised' (the one-time Haiku backfill from the
-- stored thesis), or '' (older rows, not summarised yet).

ALTER TABLE theses ADD COLUMN catalyst TEXT NOT NULL DEFAULT '';
ALTER TABLE theses ADD COLUMN why TEXT NOT NULL DEFAULT '';
ALTER TABLE theses ADD COLUMN risks TEXT NOT NULL DEFAULT '';
ALTER TABLE theses ADD COLUMN exit_plan TEXT NOT NULL DEFAULT '';
ALTER TABLE theses ADD COLUMN sizing TEXT NOT NULL DEFAULT '';
ALTER TABLE theses ADD COLUMN review_note TEXT NOT NULL DEFAULT '';
ALTER TABLE theses ADD COLUMN reasoning_by TEXT NOT NULL DEFAULT '';
