-- Видаляє користувачів, створених автотестами (і всі їхні записи/чати/коди через ON DELETE CASCADE).
-- Запуск (docker compose з бекенду):
--   docker compose exec -T postgres-db psql -U postgres -d moodflow_db < tools/cleanup_qa_users.sql
DELETE FROM users
WHERE email LIKE 'qa\_%@example.com'
   OR email LIKE 'new\_%@example.com'
   OR email LIKE 'logs\_%@example.com';
