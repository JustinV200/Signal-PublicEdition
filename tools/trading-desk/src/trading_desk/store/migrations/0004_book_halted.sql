-- 0004: the drawdown-halt flag on books (spec 7.17). Set when check_order's decision says
-- halt_book; the books package reads it into BookLedger.halted so every later entry is
-- refused until the owner clears it.

ALTER TABLE books ADD COLUMN halted INTEGER NOT NULL DEFAULT 0 CHECK (halted IN (0, 1));
