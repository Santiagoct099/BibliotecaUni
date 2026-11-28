"""Prueba de interfaz con navegador aislado; el puente Python usa HTTP local para la API."""
from pathlib import Path
from playwright.sync_api import sync_playwright
from urllib.request import build_opener, HTTPCookieProcessor, Request
from urllib.error import HTTPError
from http.cookiejar import CookieJar
import json, sys, uuid

root=Path(__file__).resolve().parents[1]
web=root/'web'
html=(web/'index.html').read_text().replace('<link rel="stylesheet" href="/styles.css">','<style>'+(web/'styles.css').read_text()+'</style>').replace('<script src="/app.js" defer></script>','')
js=(web/'app.js').read_text()
jar=CookieJar()
opener=build_opener(HTTPCookieProcessor(jar))

def bridge(source,url,method='GET',body='',csrf=''):
    req=Request('http://127.0.0.1:5000'+url, data=body.encode('utf-8') if method!='GET' else None, method=method)
    if method!='GET':
        req.add_header('Content-Type','application/json')
        req.add_header('X-CSRF-Token',csrf)
    try:
        with opener.open(req,timeout=15) as res:
            raw=res.read();return {'status':res.status,'body':json.loads(raw) if raw else {}}
    except HTTPError as err:
        raw=err.read();return {'status':err.code,'body':json.loads(raw) if raw else {}}

with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1440,'height':900},device_scale_factor=1)
    errors=[]
    page.on('pageerror',lambda err: errors.append(str(err)))
    page.on('console',lambda msg: errors.append('console:'+msg.text) if msg.type=='error' else None)
    page.expose_binding('__apiBridge',bridge)
    page.set_content(html)
    page.evaluate('''()=>{window.fetch = async (url,opts={})=>{
        const r=await window.__apiBridge(url,opts.method||'GET',opts.body||'',opts.headers?.['X-CSRF-Token']||'');
        return {ok:r.status>=200 && r.status<300,status:r.status,json:async()=>r.body};
    }}''')
    page.evaluate(js)
    page.wait_for_selector('.book-card')
    print('1. HOME',page.locator('h1').first.inner_text(),'errors:',errors)
    page.screenshot(path=str(root/'capturas/01_inicio.png'),full_page=True)
    page.get_by_role('button',name='Explorar libros').first.click()
    page.wait_for_selector('#catalogGrid .book-card')
    assert page.locator('#catalogGrid .book-card').count()==18
    page.screenshot(path=str(root/'capturas/02_catalogo.png'),full_page=True)
    page.locator('#catalogSearch').fill('Quintana')
    assert page.locator('#catalogGrid .book-card').count()==2
    page.locator('#catalogSearch').fill('')
    print('2. FILTER 2 books by Pilar Quintana')
    # First apartar should show signup.
    page.locator('#catalogGrid [data-action="book-add"]').first.click()
    page.wait_for_selector('#authForm')
    assert page.locator('#authName').count()==1
    page.locator('#authName').fill('Lector Prueba Visual')
    page.locator('#authEmail').fill('prueba_'+uuid.uuid4().hex[:10]+'@example.test')
    page.locator('#authPassword').fill('VisualDemo2026!')
    page.locator('#authForm button[type=submit]').click()
    page.wait_for_selector('.cart-line',timeout=25000)
    print('3. Registered and cart',page.locator('.cart-line').count())
    page.screenshot(path=str(root/'capturas/03_carrito.png'),full_page=False)
    page.locator('[data-action="checkout"]').click()
    page.wait_for_selector('#checkoutForm')
    page.locator('#checkoutForm button[type=submit]').click()
    page.wait_for_selector('[data-action="receipt-my"]',timeout=20000)
    assert '¡Reserva confirmada!' in page.locator('.modal-heading').inner_text()
    print('4. Completed demo payment and reservation')
    page.screenshot(path=str(root/'capturas/04_confirmacion.png'),full_page=False)
    page.locator('[data-action="receipt-my"]').click()
    page.wait_for_selector('.reservation-card')
    print('5. My reservations',page.locator('.reservation-card').count())
    # Logout and login as admin.
    page.locator('#userButton').click()
    page.wait_for_selector('[data-action="logout"]')
    page.locator('[data-action="logout"]').click()
    page.wait_for_selector('#userButtonText',state='visible')
    page.locator('#userButton').click()
    page.wait_for_selector('#authForm')
    page.locator('#authEmail').fill('admin@raices.local')
    page.locator('#authPassword').fill('AdminDemo2026!')
    page.locator('#authForm button[type=submit]').click()
    page.wait_for_selector('.admin-sidebar',timeout=25000)
    print('6. Admin dashboard')
    page.screenshot(path=str(root/'capturas/05_administracion.png'),full_page=True)
    page.locator('[data-admin-tab="accounting"]').first.click()
    page.wait_for_selector('.finance-card')
    print('7. Finance amount',page.locator('.finance-card strong').first.inner_text())
    page.screenshot(path=str(root/'capturas/06_contabilidad.png'),full_page=True)
    page.locator('[data-admin-tab="users"]').first.click()
    page.wait_for_selector('.data-table')
    assert page.locator('.data-table tbody tr').count()>=3
    print('8. Users admin',page.locator('.data-table tbody tr').count())
    page.locator('[data-admin-tab="backup"]').first.click()
    page.wait_for_selector('[data-action="backup-verify"]')
    page.locator('[data-action="backup-verify"]').click()
    page.wait_for_selector('#backupResult .notice',timeout=25000)
    print('9. Recovery verified',page.locator('#backupResult').inner_text()[:120])
    page.screenshot(path=str(root/'capturas/07_respaldo.png'),full_page=True)
    print('Page errors:',errors)
    assert not errors, errors
    # Una última captura del inicio en pantalla pequeña.
    movil=browser.new_page(viewport={'width':390,'height':844},device_scale_factor=1)
    movil.expose_binding('__apiBridge',bridge)
    movil.set_content(html)
    movil.evaluate('''()=>{window.fetch = async (url,opts={})=>{
        const respuesta=await window.__apiBridge(url,opts.method||'GET',opts.body||'',opts.headers?.['X-CSRF-Token']||'');
        return {ok:respuesta.status>=200&&respuesta.status<300,status:respuesta.status,json:async()=>respuesta.body};
    }}''')
    movil.evaluate(js)
    movil.wait_for_selector('.hero-title')
    assert movil.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    movil.screenshot(path=str(root/'capturas/08_movil.png'),full_page=True)
    print('10. Pantalla móvil sin desbordamiento')
    movil.close()
    browser.close()
