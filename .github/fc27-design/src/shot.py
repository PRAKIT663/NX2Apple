import sys
from playwright.sync_api import sync_playwright
jobs=[('icon',1024,1024,'top=-190px&k=.5&z=-7deg&v=94%25&lamp=hidden'),('cover',1100,1179,'top=40px&k=.4&z=-8deg&v=62%25&x=45%25&marks=hidden'),('activation',1280,1179,'top=70px&k=.6&z=-10deg&v=70%25')]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
    for n,w,h,q in jobs:
        pg=b.new_page(viewport={'width':w,'height':h}); pg.goto(f'file://{sys.argv[1]}/art.html?{q}'); pg.wait_for_timeout(500); pg.screenshot(path=f'/tmp/fc-{n}.png'); pg.close()
    b.close()
