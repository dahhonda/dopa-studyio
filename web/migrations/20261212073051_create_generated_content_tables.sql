-- create generated content tables
-- LLM が生成するテーブル（knowledge_items / posts）。パイプラインが書き込み、画面は読むだけ。
-- 列の意味は schemas/knowledge_extraction.schema.json と schemas/post_generation.schema.json に対応する。

create table public.knowledge_items (
  id            uuid primary key default gen_random_uuid(),
  owner_id      text not null default auth.uid() references auth."user"(id) on delete cascade,
  material_id   uuid not null references public.materials(id) on delete cascade,
  chunk_id      uuid not null references public.chunks(id) on delete cascade,
  generation_id uuid not null,
  summary       text not null,
  importance    smallint not null check (importance between 1 and 5),
  source_type   text not null check (source_type in ('explicit', 'inferred', 'supplemental')),
  page_refs     integer[] not null,
  topics        text[] not null default '{}',
  created_at    timestamptz not null default now()
);
create index knowledge_items_owner_idx on public.knowledge_items (owner_id);
create index knowledge_items_material_idx on public.knowledge_items (material_id, generation_id);
create index knowledge_items_chunk_idx on public.knowledge_items (chunk_id);

create table public.posts (
  id                uuid primary key default gen_random_uuid(),
  owner_id          text not null default auth.uid() references auth."user"(id) on delete cascade,
  material_id       uuid not null references public.materials(id) on delete cascade,
  knowledge_item_id uuid not null references public.knowledge_items(id) on delete cascade,
  generation_id     uuid not null,
  style             text not null check (style in ('surprise', 'question', 'tips', 'quiz')),
  body              text not null,
  detail            text not null,
  -- style = 'quiz' のときだけ持つ（schemas/post_generation.schema.json の Quiz）
  quiz              jsonb,
  page_refs         integer[] not null,
  created_at        timestamptz not null default now(),
  check ((style = 'quiz') = (quiz is not null))
);
create index posts_owner_idx on public.posts (owner_id, created_at desc);
create index posts_material_idx on public.posts (material_id, generation_id);
create index posts_knowledge_item_idx on public.posts (knowledge_item_id);

alter table public.knowledge_items enable row level security;
alter table public.posts enable row level security;

create policy "knowledge_items_select_own" on public.knowledge_items for select
  to authenticated using ((select auth.uid()) = owner_id);
create policy "posts_select_own" on public.posts for select
  to authenticated using ((select auth.uid()) = owner_id);

grant select on public.knowledge_items, public.posts to authenticated;
grant select, insert, update, delete on public.knowledge_items, public.posts to service_role;
