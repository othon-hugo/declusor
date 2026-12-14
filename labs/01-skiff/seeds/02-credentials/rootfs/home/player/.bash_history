ls -la /var/www/html
cat /var/www/html/.env
git config --global credential.helper store
curl -u admin:SkiffAdminPass2026 http://127.0.0.1:8081/backups/
mysql -h 10.10.20.15 -u root -p'SkiffRootpass!99' -e "SHOW DATABASES;"
sudo -l
