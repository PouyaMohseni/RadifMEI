# The site (the editor, Books, Compare, Search, the front page) as static files behind nginx, for radif.simssa.ca.
# Built by .github/workflows/radif-site-image.yml from a context with html/ (build.py's site/) and nginx.conf.
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY html/ /usr/share/nginx/html/
