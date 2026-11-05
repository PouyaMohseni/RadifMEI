-- Radif Editor: accounts and saved pieces.
-- Without an account: read only (the site's examples, public pieces, pieces shared by link).
-- With an account: up to 10 pieces of your own. A superuser edits anything, and approves pieces into the menu.

-- who is who: one row per account, made when the account is made
create table public.profiles (
  id uuid primary key references auth.users on delete cascade,
  name text not null default '' check (length(name) <= 80),
  role text not null default 'user' check (role in ('user', 'superuser')),
  created_at timestamptz not null default now()
);

create or replace function public.is_superuser() returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.profiles where id = auth.uid() and role = 'superuser');
$$;

create or replace function public.new_profile() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id, name) values (new.id, coalesce(new.raw_user_meta_data ->> 'name', ''));
  return new;
end $$;
create trigger on_auth_user_created after insert on auth.users for each row execute function public.new_profile();

-- a piece: the music (.rt) and its alignment (.align.json), as the editor's two files
--   private  only the owner (and superusers)
--   link     anyone with its link /p/<id>
--   pending  made public by its owner, waiting: a superuser approves (public) or sends it back (link)
--   public   in the menu for everyone (set by a superuser; a user's "public" becomes pending)
create table public.pieces (
  id text primary key default ('u' || substr(md5(random()::text || clock_timestamp()::text), 1, 7)),
  owner uuid not null default auth.uid() references auth.users on delete cascade,
  example text unique,                      -- the site example this piece replaces (superusers only), or null
  title text not null default '' check (length(title) <= 200),
  folder text not null default '' check (length(folder) <= 200),   -- the menu folder: "Segah / Daramad 1"
  rt text not null default '' check (length(rt) <= 200000),
  align jsonb check (pg_column_size(align) <= 1000000),           -- page images go to storage, not in here
  status text not null default 'private' check (status in ('private', 'link', 'pending', 'public')),
  reviewed_by uuid references auth.users,
  reviewed_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index pieces_owner on public.pieces (owner);
create index pieces_status on public.pieces (status);

-- the rules a user cannot get round from the browser: ten pieces each; only a superuser makes a piece public,
-- replaces a site example, or changes who owns a piece
create or replace function public.piece_rules() returns trigger
language plpgsql security definer set search_path = '' as $$
declare su boolean := public.is_superuser();
begin
  if tg_op = 'INSERT' and not su
     and (select count(*) from public.pieces where owner = new.owner) >= 10 then
    raise exception 'You can keep 10 pieces. Delete one to save another.';
  end if;
  if not su then
    -- a user may make a piece public: it waits for a superuser's approval (pending) before the menu shows it
    if new.status = 'public' and (tg_op = 'INSERT' or old.status <> 'public') then
      new.status := 'pending';
    end if;
    if new.example is not null and (tg_op = 'INSERT' or new.example is distinct from old.example) then
      raise exception 'Only a superuser edits the site''s examples.';
    end if;
    if tg_op = 'UPDATE' and (new.owner <> old.owner or new.reviewed_by is distinct from old.reviewed_by
                             or new.reviewed_at is distinct from old.reviewed_at) then
      raise exception 'Not allowed.';
    end if;
    -- a public piece edited by its owner goes back for approval
    if tg_op = 'UPDATE' and old.status = 'public' and (new.rt <> old.rt or new.align is distinct from old.align) then
      new.status := 'pending';
    end if;
  elsif tg_op = 'UPDATE' and new.status is distinct from old.status and new.status in ('public', 'link') then
    new.reviewed_by := auth.uid(); new.reviewed_at := now();
  end if;
  new.updated_at := now();
  return new;
end $$;
create trigger pieces_rules before insert or update on public.pieces for each row execute function public.piece_rules();

-- who sees and changes what
alter table public.profiles enable row level security;
alter table public.pieces enable row level security;

-- names are shown beside public pieces (a profile holds no e-mail address)
create policy "names are public" on public.profiles for select using (true);
create policy "your own name, or a superuser" on public.profiles for update to authenticated
  using (id = auth.uid() or public.is_superuser());

-- roles change only by a superuser, or from the server (the dashboard, SQL: no signed-in user)
create or replace function public.profile_rules() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.role is distinct from old.role and auth.uid() is not null and not public.is_superuser() then
    raise exception 'Only a superuser changes roles.';
  end if;
  if new.id <> old.id then raise exception 'Not allowed.'; end if;
  return new;
end $$;
create trigger profiles_rules before update on public.profiles for each row execute function public.profile_rules();

create policy "read: public, own, or a superuser" on public.pieces for select
  using (status = 'public' or owner = auth.uid() or public.is_superuser());

-- a piece shared by link is opened by its ID (get_piece), never listed: only who has the link finds it
create or replace function public.get_piece(pid text) returns setof public.pieces
language sql stable security definer set search_path = '' as $$
  select * from public.pieces
  where id = pid and (status in ('public', 'link', 'pending') or owner = auth.uid() or public.is_superuser());
$$;
grant execute on function public.get_piece(text) to anon, authenticated;
create policy "save your own" on public.pieces for insert to authenticated
  with check (owner = auth.uid());
create policy "edit your own, or a superuser" on public.pieces for update to authenticated
  using (owner = auth.uid() or public.is_superuser());
create policy "delete your own, or a superuser" on public.pieces for delete to authenticated
  using (owner = auth.uid() or public.is_superuser());

-- the owner's name beside a public piece (no e-mail addresses)
create or replace view public.piece_list with (security_invoker = true) as
  select p.id, p.title, p.folder, p.status, p.example, p.updated_at, p.owner, pr.name as owner_name
  from public.pieces p left join public.profiles pr on pr.id = p.owner;

-- the trigger functions are not for calling from the browser
revoke execute on function public.new_profile() from public, anon, authenticated;
revoke execute on function public.piece_rules() from public, anon, authenticated;
revoke execute on function public.profile_rules() from public, anon, authenticated;
