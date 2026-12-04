-- Apply to a fresh Supabase project after provisioning the restricted zuxterx_app login.
create schema zuxterx;
revoke all on schema zuxterx from public,anon,authenticated;
create table zuxterx.profiles(id uuid primary key references auth.users on delete cascade, data jsonb not null);
create table zuxterx.posts(id uuid primary key default gen_random_uuid(), data jsonb not null);
create table zuxterx.tickets(id uuid primary key default gen_random_uuid(), data jsonb not null);
create table zuxterx.achievements(id uuid primary key default gen_random_uuid(), data jsonb not null);
create table zuxterx.messages(id uuid primary key default gen_random_uuid(), data jsonb not null);
create table zuxterx.notifications(id uuid primary key default gen_random_uuid(), data jsonb not null);
create index posts_author on zuxterx.posts ((data->>'authorId'));
create index posts_created on zuxterx.posts ((data->>'createdAt') desc);
create index messages_recipient on zuxterx.messages ((data->>'toId'),(data->>'createdAt') desc);
create index messages_sender on zuxterx.messages ((data->>'fromId'),(data->>'createdAt') desc);
create index notifications_recipient on zuxterx.notifications ((data->>'userId'),(data->>'createdAt') desc);
create index tickets_owner on zuxterx.tickets ((data->>'userId'));
create function zuxterx.sync_profile() returns trigger language plpgsql security definer set search_path='' as $$
begin
insert into zuxterx.profiles(id,data) values(new.id,jsonb_build_object('name',coalesce(new.raw_user_meta_data->>'name',''),'email',new.email,'roles',jsonb_build_array('member'),'createdAt',new.created_at))
on conflict(id) do update set data=zuxterx.profiles.data || jsonb_build_object('email',new.email);
return new;
end $$;
create trigger sync_zuxterx_profile after insert or update of email on auth.users for each row execute function zuxterx.sync_profile();
create function zuxterx.delete_account(account_id uuid) returns void language sql security definer set search_path='' as $$ delete from auth.users where id=account_id $$;
revoke all on all functions in schema zuxterx from public;
grant usage on schema zuxterx to zuxterx_app;
grant select,insert,update,delete on all tables in schema zuxterx to zuxterx_app;
grant execute on function zuxterx.delete_account(uuid) to zuxterx_app;
create table zuxterx.admin_sessions(token_hash text primary key, email text not null, expires_at timestamptz not null);
grant select, insert, delete on zuxterx.admin_sessions to zuxterx_app;
