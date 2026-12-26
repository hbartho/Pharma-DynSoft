# Application et API : règles communes aux accès HTTP et HTTPS
root /usr/share/nginx/html;
index index.html;
client_max_body_size 50m;

gzip on;
gzip_types text/plain text/css application/json application/javascript image/svg+xml;

location /api/ {
    proxy_pass http://backend:8001;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 300s;
}

location = /service-worker.js {
    add_header Cache-Control "no-cache, no-store, must-revalidate";
    try_files $uri =404;
}

location = /version.txt {
    add_header Cache-Control "no-cache, no-store, must-revalidate";
    try_files $uri =404;
}

location = /index.html {
    add_header Cache-Control "no-cache";
}

location /static/ {
    add_header Cache-Control "public, max-age=31536000, immutable";
    try_files $uri =404;
}

location / {
    try_files $uri $uri/ /index.html;
}
