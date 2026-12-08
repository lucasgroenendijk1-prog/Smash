"""Test de Render-versie van SMASH. met een nagebootste database.
Gebruik: python3 tools/test_render.py   (vanuit de map van de repo)"""
import asyncio, pathlib, json, sys
from collections import Counter
from playwright.async_api import async_playwright
REPO = pathlib.Path(__file__).resolve().parent.parent
MOCK = (REPO/'tools'/'mock-supabase.js').read_text()
CFG = "window.SMASH_CONFIG={supabaseUrl:'https://x.supabase.co',supabaseKey:'k',ownerEmails:['test@smash.nl']};"
ok = True

async def new_page(b, fail=False):
    ctx = await b.new_context(viewport={'width':390,'height':844}, ignore_https_errors=True)
    async def handle(route):
        u = route.request.url
        if 'supabase-js' in u:
            return await route.fulfill(body=('window.MOCK_FAIL=true;' if fail else '')+MOCK, content_type='application/javascript')
        if u.startswith('https://smash.test/'):
            name = u.split('https://smash.test/')[1].split('#')[0].split('?')[0] or 'index.html'
            if name == 'config.js': return await route.fulfill(body=CFG, content_type='application/javascript')
            f = REPO/name
            return await (route.fulfill(path=str(f)) if f.exists() else route.fulfill(status=404, body='nf'))
        return await route.abort()
    await ctx.route('**/*', handle)
    page = await ctx.new_page(); page.set_default_timeout(8000)
    errs = []
    page.on('pageerror', lambda e: errs.append(str(e)))
    page.on('console', lambda m: m.type=='error' and 'Failed to load resource' not in m.text and errs.append(m.text))
    return page, errs

def check(name, cond, info=''):
    global ok
    print(('OK   ' if cond else 'FOUT ') + name + (('  — ' + info) if info else ''))
    ok = ok and cond

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        # 1. kapotte database -> melding
        page, errs = await new_page(b, fail=True)
        await page.goto('https://smash.test/'); await page.wait_for_timeout(2000)
        check('melding bij kapotte database', 'Even geen verbinding' in await page.inner_text('#app'))
        # 2. registreren + vragenlijst
        page, errs = await new_page(b)
        await page.goto('https://smash.test/'); await page.wait_for_timeout(1500)
        check('inlogscherm', 'Inloggen' in await page.inner_text('#app'))
        await page.click('text=Maak er een aan'); await page.wait_for_timeout(400)
        await page.fill('#auth_email','test@smash.nl'); await page.fill('#auth_password','geheim1234')
        await page.click('form button[type=submit]'); await page.wait_for_timeout(2500)
        await page.fill('#name','Test Speler'); await page.fill('#username','testspeler')
        if await page.query_selector('#clubChecks input[type=checkbox]'):
            await page.check('#clubChecks input[type=checkbox] >> nth=0')
        elif await page.query_selector('#obClubSearch'):
            await page.fill('#obClubSearch', 'Alkmaar'); await page.wait_for_timeout(600)
            res = await page.query_selector('#obClubRes button, #obClubRes [role=option], #obClubRes li, #obClubRes a')
            if res: await res.click(); await page.wait_for_timeout(400)
        for sel,val in [('#age','30'),('#city','Alkmaar')]:
            if await page.query_selector(sel): await page.fill(sel,val)
        for sel in ['#level','#gender']:
            el = await page.query_selector(sel)
            if el and await el.evaluate("e=>e.tagName")=='SELECT':
                opts = await el.evaluate("e=>[...e.options].map(o=>o.value).filter(Boolean)")
                if opts: await page.select_option(sel, opts[len(opts)//2])
        await page.click('#obForm button[type=submit]'); await page.wait_for_timeout(2500)
        t = await page.inner_text('#app')
        check('account + vragenlijst', 'Wat is je naam' not in t and 'Inloggen' not in t[:200] and len(t) > 100, t.replace('\n',' | ')[:120])
        # 3. alle schermen
        for r in ['feed','ranglijst','spelen','baan-huren','chat','profiel','shop','clubkaart','zoeken','te-bevestigen']:
            await page.goto('https://smash.test/#/'+r); await page.wait_for_timeout(1200)
            t = await page.inner_text('#app')
            check('scherm '+r, len(t) > 80 and 'Even geen verbinding' not in t, t.replace('\n',' | ')[60:150])
        # 4. potje plannen
        await page.goto('https://smash.test/#/plan/nieuw'); await page.wait_for_timeout(2000)
        try:
            await page.click('main button:has-text("MORGEN")'); await page.click('main button:has-text("Avond")')
            await page.click('main button:has-text("4 spelers")'); await page.click('main button:has-text("Peiling versturen")')
            await page.wait_for_timeout(2500)
            check('peiling versturen', 'Peiling verstuurd' in await page.inner_text('#app'))
        except Exception as e:
            check('peiling versturen', False, str(e).splitlines()[0])
        # 5. uitnodiging: link moet naar deze site wijzen + gast vult code in
        link = ''
        hrefs = await page.evaluate("[...document.querySelectorAll('a.whatsapp, a[href*=wa]')].map(a => decodeURIComponent(a.getAttribute('href') || ''))")
        import re as _re2
        for h in hrefs:
            m2 = _re2.search(r'https?://[^\s]+/#/plan/[A-Z0-9]{6}', h)
            if m2: link = m2.group(0); break
        if not link: link = 'geen link gevonden in ' + str(len(hrefs)) + ' WhatsApp-knop(pen)'
        check('uitnodigingslink wijst naar deze site', link.startswith('https://smash.test/#/plan/'), link)
        t = await page.inner_text('#app')
        import re as _re
        m = _re.search(r'code ([A-Z0-9]{6})', t)
        code = m.group(1) if m else None
        check('code van peiling gevonden', bool(code), code or '')
        if code:
            await page.evaluate("localStorage.removeItem('padel_session_email')")
            await page.goto('https://smash.test/#/'); await page.reload(); await page.wait_for_timeout(2000)
            form = await page.query_selector('form.plan-codeform')
            check('gast ziet code-invulveld', bool(form))
            if form:
                await page.fill('form.plan-codeform input', code.lower()[:3] + ' ' + code.lower()[3:])
                await page.click('form.plan-codeform button'); await page.wait_for_timeout(2500)
                t = await page.inner_text('#app')
                check('gast opent peiling met code', 'niet gevonden' not in t and 'Padellen' in t, t.replace('\n',' | ')[:120])
        db = json.loads(await page.evaluate("localStorage.getItem('MOCKDB')"))
        print('database:', dict(Counter(v['coll'] for v in db.values())))
        check('geen JavaScript-fouten', not errs, '; '.join(errs[:3]))
        await b.close()
    sys.exit(0 if ok else 1)

asyncio.run(main())
