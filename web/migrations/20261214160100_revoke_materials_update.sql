-- revoke materials update
-- 資料の状態などの列（status・current_generation_id など）は、パイプラインが service_role で書く。
-- 利用者は資料を作るか消すだけなので、更新の権限を外す（アップロード URL の発行は status が uploading の
-- 資料にだけ許しているので、利用者が status を戻して PDF を上書きし直せないようにする）。
drop policy "materials_update_own" on public.materials;
revoke update on public.materials from authenticated;
