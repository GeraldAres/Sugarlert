-- SugarLert Guided Implementation: JOIN and SUBQUERY examples.
-- These statements are read-only. Replace the marked user id with the
-- Django auth_user.id for a dedicated test account before running them.

-- JOIN: Food Log with Daily Limit
-- The 26th row is a lookahead so the app can show a Next page link while
-- rendering 25 rows. Change OFFSET to (page_number - 1) * 25 for later pages.
SELECT
    to_char(
        fe.eaten_at AT TIME ZONE 'Asia/Manila',
        'YYYY-MM-DD HH24:MI:SS'
    ) AS eaten_at_manila,
    fe.food_name,
    fe.sugar_g,
    fe.calories,
    COALESCE(NULLIF(up.display_name, ''), au.username) AS logged_by,
    up.daily_sugar_limit_g,
    CASE
        WHEN up.daily_sugar_limit_g > 0
        THEN ROUND(fe.sugar_g * 100.0 / up.daily_sugar_limit_g, 1)
        ELSE NULL
    END AS percent_daily_limit
FROM public.home_foodentry AS fe
INNER JOIN public.auth_user AS au
    ON au.id = fe.user_id
LEFT OUTER JOIN public.user_profile AS up
    ON up.user_id = au.id
WHERE fe.user_id = 12345 -- USER_ID_PLACEHOLDER
ORDER BY fe.eaten_at DESC, fe.id DESC
LIMIT 26
OFFSET 0;

-- SUBQUERY: Higher Than Your Average
-- The correlated AVG subquery in WHERE is the same filter used by the ORM.
-- The scalar AVG selections provide the average and grams-over columns for
-- comparison with the app; only the current user's rows are returned.
SELECT
    fe.food_name,
    to_char(
        fe.eaten_at AT TIME ZONE 'Asia/Manila',
        'YYYY-MM-DD HH24:MI:SS'
    ) AS eaten_at_manila,
    fe.sugar_g,
    (
        SELECT AVG(avg_entry.sugar_g)
        FROM public.home_foodentry AS avg_entry
        WHERE avg_entry.user_id = fe.user_id
        GROUP BY avg_entry.user_id
    ) AS average_sugar_g,
    fe.sugar_g - (
        SELECT AVG(avg_entry.sugar_g)
        FROM public.home_foodentry AS avg_entry
        WHERE avg_entry.user_id = fe.user_id
        GROUP BY avg_entry.user_id
    ) AS grams_over_average
FROM public.home_foodentry AS fe
WHERE fe.user_id = 12345 -- USER_ID_PLACEHOLDER
  AND fe.sugar_g > (
      SELECT AVG(avg_entry.sugar_g)
      FROM public.home_foodentry AS avg_entry
      WHERE avg_entry.user_id = fe.user_id
      GROUP BY avg_entry.user_id
  )
ORDER BY fe.sugar_g DESC, fe.eaten_at DESC, fe.id DESC;
