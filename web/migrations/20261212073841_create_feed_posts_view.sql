-- create feed posts view
-- タイムラインに出す投稿: 各資料の表示中の世代（materials.current_generation_id）の投稿だけ。
-- 再生成中の新しい世代や、消される前の古い世代は出さない。
-- security_invoker にして、呼び出したユーザーの権限で posts / materials の RLS が効くようにする。
create view public.feed_posts
with (security_invoker = true) as
select
  p.id,
  p.owner_id,
  p.material_id,
  p.knowledge_item_id,
  p.style,
  p.body,
  p.detail,
  p.quiz,
  p.page_refs,
  p.created_at,
  k.topics,
  k.importance,
  m.title as material_title,
  m.account_name,
  m.account_avatar_seed
from public.posts p
join public.materials m on m.id = p.material_id and m.current_generation_id = p.generation_id
join public.knowledge_items k on k.id = p.knowledge_item_id;

grant select on public.feed_posts to authenticated;
