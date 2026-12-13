-- create shorts
-- ショート動画（schemas/episode.schema.json のエピソード JSON と、合成した音声）。
-- パイプラインが書き込み、画面は読むだけ。知識項目と同じ世代（generation_id）に属し、世代の切り替えで古いものは消える。

create table public.shorts (
  id                uuid primary key default gen_random_uuid(),
  owner_id          text not null default auth.uid() references auth."user"(id) on delete cascade,
  material_id       uuid not null references public.materials(id) on delete cascade,
  knowledge_item_id uuid not null references public.knowledge_items(id) on delete cascade,
  generation_id     uuid not null,
  episode           jsonb not null,
  -- 音声タスクが書く。セリフをつないだ 1 本の音声と、セリフごとの開始・終了の秒数（エピソードのセリフの並び順）
  audio_s3_key      text,
  timeline          jsonb,
  duration_seconds  real,
  created_at        timestamptz not null default now()
);
create index shorts_owner_idx on public.shorts (owner_id);
create index shorts_material_idx on public.shorts (material_id, generation_id);
create index shorts_knowledge_item_idx on public.shorts (knowledge_item_id);

alter table public.shorts enable row level security;

create policy "shorts_select_own" on public.shorts for select
  to authenticated using ((select auth.uid()) = owner_id);

grant select on public.shorts to authenticated;
grant select, insert, update, delete on public.shorts to service_role;

-- 動画画面に出すショート: 各資料の表示中の世代のもので、音声ができているものだけ
create view public.feed_shorts
with (security_invoker = true) as
select
  s.id,
  s.owner_id,
  s.material_id,
  s.episode,
  s.audio_s3_key,
  s.timeline,
  s.duration_seconds,
  s.created_at,
  k.importance,
  m.title as material_title,
  m.account_name,
  m.account_avatar_seed
from public.shorts s
join public.materials m on m.id = s.material_id and m.current_generation_id = s.generation_id
join public.knowledge_items k on k.id = s.knowledge_item_id
where s.audio_s3_key is not null;

grant select on public.feed_shorts to authenticated;
