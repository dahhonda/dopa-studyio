-- create pipeline tables
-- パイプラインが書き込み、画面は読むだけのテーブル（jobs / chunks / figures）。
-- 書き込みは SigV4 署名の service_role で行うので、authenticated には select だけを許す。
-- 資料を消したときは外部キーの on delete cascade でまとめて消える（RLS は外部キーの連鎖削除には効かない）。

-- 再生成中は新旧の世代が同時に存在するので、表示する世代を資料側で指す
alter table public.materials add column current_generation_id uuid;

-- ジョブ（資料管理画面の進捗表示の元）
create table public.jobs (
  id                uuid primary key default gen_random_uuid(),
  owner_id          text not null default auth.uid() references auth."user"(id) on delete cascade,
  material_id       uuid not null references public.materials(id) on delete cascade,
  kind              text not null check (kind in ('parse', 'generate', 'tts')),
  status            text not null default 'pending'
                      check (status in ('pending', 'running', 'succeeded', 'failed')),
  -- running 中の細かい段階（例: waiting_gpu, extracting, writing_posts）
  phase             text,
  progress_done     integer not null default 0,
  progress_total    integer,
  sfn_execution_arn text,
  error             text,
  started_at        timestamptz,
  finished_at       timestamptz,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);
create index jobs_owner_idx on public.jobs (owner_id);
create index jobs_material_idx on public.jobs (material_id, created_at desc);

-- しおり単位のチャンク（原文抜粋の表示元）
create table public.chunks (
  id          uuid primary key default gen_random_uuid(),
  owner_id    text not null default auth.uid() references auth."user"(id) on delete cascade,
  material_id uuid not null references public.materials(id) on delete cascade,
  seq         integer not null,
  toc_path    text[] not null default '{}',
  page_start  integer not null,
  page_end    integer not null,
  text        text not null,
  created_at  timestamptz not null default now(),
  unique (material_id, seq),
  check (page_start <= page_end)
);
create index chunks_owner_idx on public.chunks (owner_id);

-- 図（v1 では解釈せず保存だけする）
create table public.figures (
  id                uuid primary key default gen_random_uuid(),
  owner_id          text not null default auth.uid() references auth."user"(id) on delete cascade,
  material_id       uuid not null references public.materials(id) on delete cascade,
  page              integer not null,
  -- PDF 座標系の [x0, y0, x1, y1]
  bbox              real[] not null,
  -- raster: 埋め込み画像 / vector: ベクター図 / page: 検出に失敗したページ全体
  kind              text not null check (kind in ('raster', 'vector', 'page')),
  original_s3_key   text not null,
  preview_s3_key    text,
  caption_candidate text,
  created_at        timestamptz not null default now()
);
create index figures_owner_idx on public.figures (owner_id);
create index figures_material_idx on public.figures (material_id, page);

alter table public.jobs enable row level security;
alter table public.chunks enable row level security;
alter table public.figures enable row level security;

create policy "jobs_select_own" on public.jobs for select
  to authenticated using ((select auth.uid()) = owner_id);
create policy "chunks_select_own" on public.chunks for select
  to authenticated using ((select auth.uid()) = owner_id);
create policy "figures_select_own" on public.figures for select
  to authenticated using ((select auth.uid()) = owner_id);

grant select on public.jobs, public.chunks, public.figures to authenticated;
grant select, insert, update, delete on public.jobs, public.chunks, public.figures to service_role;
