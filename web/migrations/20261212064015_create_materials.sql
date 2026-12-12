-- create materials
-- アップロードされた資料。タイムラインでは資料ごとの仮想アカウントとして表示する
create table public.materials (
  id                  uuid primary key default gen_random_uuid(),
  owner_id            text not null default auth.uid() references auth."user"(id) on delete cascade,
  title               text not null,
  author              text,
  s3_key              text,
  page_count          integer,
  status              text not null default 'uploading'
                        check (status in ('uploading', 'parsing', 'generating', 'ready', 'failed')),
  account_name        text,
  account_avatar_seed text,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);

create index materials_owner_idx on public.materials (owner_id);

alter table public.materials enable row level security;

create policy "materials_select_own" on public.materials for select
  to authenticated using ((select auth.uid()) = owner_id);
create policy "materials_insert_own" on public.materials for insert
  to authenticated with check ((select auth.uid()) = owner_id);
create policy "materials_update_own" on public.materials for update
  to authenticated using ((select auth.uid()) = owner_id)
  with check ((select auth.uid()) = owner_id);
create policy "materials_delete_own" on public.materials for delete
  to authenticated using ((select auth.uid()) = owner_id);

grant select, insert, update, delete on public.materials to authenticated;
-- パイプラインは SigV4 署名の service_role で書き込む（RLS は迂回する）
grant select, insert, update, delete on public.materials to service_role;
