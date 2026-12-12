-- SQLite cross-check for one synthetic book; bind a single account/session into the
-- caller's holdings, cash_snapshot and decomposition staging tables.
-- holdings(instrument PRIMARY KEY, quantity, price, pooled, composition_stale)
-- composition(instrument, issuer, weight) has one row per instrument/issuer pair
-- cash_snapshot(value) contains exactly one reconciled book cash amount.
WITH readiness AS (
  SELECT NOT EXISTS (
    SELECT 1 FROM holdings h LEFT JOIN composition c USING(instrument)
    WHERE h.quantity <> 0
    GROUP BY h.instrument, h.composition_stale
    HAVING h.composition_stale = 1 OR COUNT(c.issuer) = 0 OR ABS(SUM(c.weight) - 1) > 0.0000001
  ) AS ready
),
net_assets AS (
  SELECT SUM(quantity * price) + (SELECT value FROM cash_snapshot) AS nav
  FROM holdings
)
SELECT c.issuer, SUM(h.quantity * h.price * c.weight) / n.nav AS total_share,
       SUM(CASE WHEN h.pooled = 1 THEN h.quantity * h.price * c.weight ELSE 0 END) / n.nav AS pooled_share
FROM holdings h JOIN composition c USING(instrument)
CROSS JOIN net_assets n CROSS JOIN readiness r
WHERE r.ready = 1 AND n.nav > 0
GROUP BY c.issuer, n.nav
ORDER BY total_share DESC, issuer;
