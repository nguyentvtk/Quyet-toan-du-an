-- CSDL Postgres (Supabase) cho webapp quyết toán.
-- Bảng nằm trong schema riêng `app` (không lộ qua REST API). Ứng dụng chỉ truy cập qua hàm
-- public.qt_rpc và phải gửi kèm khóa bí mật APP_DB_KEY (chỉ lưu dạng băm SHA-256 trong app.config).
create schema if not exists app;
revoke all on schema app from anon, authenticated;

create table if not exists app.config(key text primary key, value text not null);
create table if not exists app.users(
    id bigserial primary key, username text unique not null, full_name text not null, role text not null,
    pw_salt text not null, pw_hash text not null, active integer not null default 1);
create table if not exists app.sessions(
    token text primary key, user_id bigint not null, expires_at double precision not null);
create table if not exists app.projects(
    id bigserial primary key, ten_du_an text not null, ma_du_an text, status text not null default 'nhap',
    created_at text not null, created_by text, updated_at text);
create table if not exists app.forms(
    project_id bigint not null references app.projects(id) on delete cascade, code text not null,
    data text not null, updated_at text, updated_by text, primary key(project_id, code));
create table if not exists app.attachments(
    id bigserial primary key, project_id bigint not null references app.projects(id) on delete cascade,
    form text, loai text not null, filename text not null, stored_path text not null, size bigint not null,
    uploaded_by text, uploaded_at text not null);
create table if not exists app.logs(
    id bigserial primary key, project_id bigint not null references app.projects(id) on delete cascade,
    ts text not null, username text, action text not null, form text, field text,
    old_value text, new_value text, note text);
create index if not exists idx_logs_project on app.logs(project_id, id);
create table if not exists app.account_logs(
    id bigserial primary key, ts text not null, username text not null, action text not null,
    target text, note text);
create table if not exists app.blobs(
    key text primary key, project_id bigint references app.projects(id) on delete cascade, data text not null);

alter table app.config enable row level security;
alter table app.users enable row level security;
alter table app.sessions enable row level security;
alter table app.projects enable row level security;
alter table app.forms enable row level security;
alter table app.attachments enable row level security;
alter table app.logs enable row level security;
alter table app.blobs enable row level security;
alter table app.account_logs enable row level security;

create or replace function public.qt_rpc(p_key text, p_mode text, p_sql text)
returns jsonb language plpgsql security definer set search_path = app, pg_temp as $$
declare r jsonb;
begin
    if p_key is null or not exists (
        select 1 from app.config c
        where c.key = 'api_key_sha256' and c.value = encode(sha256(convert_to(p_key, 'UTF8')), 'hex')
    ) then
        raise exception 'unauthorized' using errcode = '28000';
    end if;
    if p_mode = 'q' then
        execute 'with t as (' || p_sql || ') select coalesce(jsonb_agg(to_jsonb(t)), ''[]''::jsonb) from t' into r;
        return r;
    end if;
    execute p_sql;
    return '[]'::jsonb;
end $$;
revoke all on function public.qt_rpc(text, text, text) from public;
grant execute on function public.qt_rpc(text, text, text) to anon, authenticated;

-- Sau khi chạy file này, đặt khóa (thay <KHÓA> bằng giá trị APP_DB_KEY):
--   insert into app.config(key, value) values('api_key_sha256', encode(sha256(convert_to('<KHÓA>', 'UTF8')), 'hex'))
--   on conflict (key) do update set value = excluded.value;
