-- create interaction tables
-- タイムラインでの自分の操作（post_reactions / post_impressions）。画面から直接書き込む。

-- 明示的な操作。v1 の並び順に使う
create table public.post_reactions (
  id         bigint generated always as identity primary key,
  owner_id   text not null default auth.uid() references auth."user"(id) on delete cascade,
  post_id    uuid not null references public.posts(id) on delete cascade,
  kind       text not null check (kind in ('like', 'bookmark', 'not_interested')),
  created_at timestamptz not null default now(),
  unique (owner_id, post_id, kind)
);
create index post_reactions_post_idx on public.post_reactions (post_id);

-- 暗黙の行動ログ。v1 では記録だけして、並び順には使わない
create table public.post_impressions (
  id         bigint generated always as identity primary key,
  owner_id   text not null default auth.uid() references auth."user"(id) on delete cascade,
  post_id    uuid not null references public.posts(id) on delete cascade,
  shown_at   timestamptz not null default now(),
  dwell_ms   integer not null check (dwell_ms >= 0),
  expanded   boolean not null default false
);
create index post_impressions_owner_idx on public.post_impressions (owner_id, shown_at desc);
create index post_impressions_post_idx on public.post_impressions (post_id);

alter table public.post_reactions enable row level security;
alter table public.post_impressions enable row level security;

create policy "post_reactions_select_own" on public.post_reactions for select
  to authenticated using ((select auth.uid()) = owner_id);
create policy "post_reactions_insert_own" on public.post_reactions for insert
  to authenticated with check ((select auth.uid()) = owner_id);
create policy "post_reactions_delete_own" on public.post_reactions for delete
  to authenticated using ((select auth.uid()) = owner_id);

create policy "post_impressions_select_own" on public.post_impressions for select
  to authenticated using ((select auth.uid()) = owner_id);
create policy "post_impressions_insert_own" on public.post_impressions for insert
  to authenticated with check ((select auth.uid()) = owner_id);

grant select, insert, delete on public.post_reactions to authenticated;
grant select, insert on public.post_impressions to authenticated;
grant select, insert, update, delete on public.post_reactions, public.post_impressions to service_role;
