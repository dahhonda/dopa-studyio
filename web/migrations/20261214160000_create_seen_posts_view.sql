-- create seen posts view
-- 既読の投稿（表示ログのある投稿）の id。表示ログ（post_impressions）は同じ投稿で何行も積み上がるので、
-- 投稿ごとに 1 行にまとめて、タイムラインが既読の判定に使う。
-- security_invoker にして、呼び出したユーザーの権限で post_impressions の RLS が効くようにする。
create view public.seen_posts
with (security_invoker = true) as
select distinct post_id
from public.post_impressions;

grant select on public.seen_posts to authenticated;
