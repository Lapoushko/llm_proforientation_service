"""Run on the local guide preview with the extended SQLite snapshot."""
from playwright.sync_api import sync_playwright
import os
import re

with sync_playwright() as p:
    browser = p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "msedge"))
    page = browser.new_page(viewport={"width": 1366, "height": 860})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(5500)
    page.goto("http://127.0.0.1:5183/")
    assert page.evaluate("""async () => {
        const {topicRoute}=await import('/TopicRoute.tsx')
        const resources=['Java для начинающих','Основы ООП','  ','Коллекции в Java']
          .map((title,i)=>({title,id:['stepik-1','openedu-2','empty','sber-1'][i]}))
        const route=topicRoute({key:'java',skill:'Java',discipline:'Программирование',resources})
        return route.steps.map(s=>s.title).join('|')===
          'Программирование|Java для начинающих|Основы ООП|Коллекции в Java|Создать класс|Самопроверка'
    }""")
    # Same URL, different IDs across the map, graph and public job directory.
    assert page.evaluate("""async () => {
        const {splitPlan}=await import('/splitPlan.ts')
        const {offersFor}=await import('/OpportunityFeed.tsx')
        const job={id:'a',type:'vacancy',title:'QA',url:'https://trudvsem.ru/vacancy/card/a/b/',link_kind:'platform'}
        const course={...job,id:'c',type:'course',url:'https://openedu.ru/course/msu/SQL/'}
        const h={role:{title:'QA'},steps:[job,course].map(item=>({item,skill:'SQL',why:'test'})),
          learning:[{key:'sql',skill:'SQL',resources:[job,course,{...course,id:'d'}]}]}
        const {work,remaining,topics}=splitPlan(h)
        const jobs=offersFor(h,[],work,[{...job,url:job.url.slice(0,-1),updated:'2026-01-01',experience:0}])
        return work.length===1 && jobs.length===1 && !remaining.length &&
          topics[0].resources.length===1 && topics[0].resources[0].type==='course'
    }""")
    page.click("#adult")
    page.fill("textarea", "Знаю Python и Excel. Интересует анализ данных. Предложи профессии и карту развития")
    page.click(".primary")
    page.locator(".openPlan").first.click()
    plan = page.locator(".orbitPlan")
    assert plan.locator(".planet").count() == 3
    page.screenshot(path="catalog_rag/.local/orbits.png",full_page=True)
    plan.locator(".planet").first.click()
    assert "Python" not in plan.locator(".routeRows").inner_text()
    assert plan.locator(".lane").count() >= 4
    labels = plan.locator(".stepTitle").all_text_contents()
    assert labels and not any(re.fullmatch(r"Материал \d+", label) for label in labels)
    extra=plan.locator(".planMaterials input").count()
    urls=[]
    for node in plan.locator(".tile:not(.aim,.branchToggle)").all():
        node.click()
        plan.locator(".stepDialog").wait_for()
        assert node.get_attribute("data-done") == "false"
        urls.extend(plan.locator(".topicLinks a").evaluate_all("a=>a.map(x=>x.href)"))
        page.keyboard.press("Escape")
        plan.locator(".stepDialog").wait_for(state="detached")
    urls.extend(plan.locator(".planMaterials a").evaluate_all("a=>a.map(x=>x.href)"))
    assert len(urls)==len(set(urls)), urls
    assert any("openedu.ru" in u for u in urls) and any("stepik.org" in u for u in urls)
    print("steps",len(urls),"unique links",extra,"extra actions")
    tile = plan.locator(".tile[data-order='1']").first
    tile.click()
    assert tile.get_attribute("data-done") == "false"
    plan.get_by_text("Отметить выполненным",exact=True).click()
    assert tile.get_attribute("data-done") == "true"
    tile.click()
    plan.get_by_text("Снять отметку",exact=True).click()
    assert tile.get_attribute("data-done") == "false"
    tile.press("Enter")
    plan.get_by_text("Отметить выполненным",exact=True).click()
    tile.press("Alt+ArrowRight")
    assert plan.locator(".tile[data-order='1']").nth(1).get_attribute("data-done") == "true"
    sizes=plan.locator(".lane").evaluate_all("rows=>rows.map(r=>r.querySelectorAll('.tile:not(.aim,.branchToggle)').length)")
    assert len(set(sizes)) > 1, sizes
    for lane in plan.locator(".lane").all():
        lane.locator(".branchToggle").click()
        assert lane.locator(".tile[data-done=false]").count()==0
        lane.locator(".branchToggle").click()
        assert lane.locator(".tile[data-done=true]").count()==0
    plan.locator(".branchToggle").first.click()
    page.get_by_text("← К обзору плана",exact=True).click()
    progress=plan.locator("progress")
    assert int(progress.get_attribute("max"))==sum(sizes)+extra
    assert int(progress.get_attribute("value"))==sizes[0]
    plan.locator(".planet").first.click()
    page.screenshot(path="catalog_rag/.local/branches.png",full_page=True)
    for width in [320,390,768,1366]:
        page.set_viewport_size({"width":width,"height":840})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.get_by_text("← К обзору плана",exact=True).click()
    plan.locator(".planet").nth(1).click()
    page.locator(".jobLink a[href^='https://trudvsem.ru/vacancy/card/']").first.wait_for()
    assert page.locator(".jobSources a").count() == 3
    assert not page.locator(".jobs button[aria-pressed]").count()
    page.fill(".jobs input[type=search]", "zzzz_not_found")
    assert not page.locator(".jobs article").count()
    page.fill(".jobs input[type=search]", "")
    assert page.locator(".jobs input[type=checkbox]").count()==1
    for width in [320,390,768,1366]:
        page.set_viewport_size({"width":width,"height":840})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.screenshot(path="catalog_rag/.local/jobs.png", full_page=True)
    page.get_by_text("← К обзору плана",exact=True).click()
    plan.locator(".planet").last.click()
    page.locator(".uniGrid a").first.wait_for()
    assert page.locator(".university:not(.programs) option").count() == 11
    page.select_option(".university:not(.programs) select", label="УрФУ")
    page.fill(".university:not(.programs) input[type=search]", "Python")
    page.check(".university input[type=checkbox]")
    assert page.locator(".uniGrid a[href^='https://openedu.ru/course/urfu/']").count() == 2
    page.fill(".university:not(.programs) input[type=search]", "")
    page.select_option(".university:not(.programs) select", index=0)
    page.uncheck(".university input[type=checkbox]")
    while page.get_by_text("Показать ещё",exact=True).count():
        page.get_by_text("Показать ещё",exact=True).click()
    courses=page.locator(".uniGrid a").evaluate_all("a=>a.map(x=>x.href)")
    assert set(urls).isdisjoint(courses)
    assert not page.locator(".planMaterials,.topicLinks,.jobs").count()
    print("extra courses",len(courses))
    page.locator(".uniProfile").first.wait_for()
    assert page.locator(".programs option").count() == 11
    page.select_option(".programs select", value="misis")
    page.fill(".programs input", "09.03.01")
    program = page.locator(".uniProfile").filter(has_text="НИТУ МИСИС · 09.03.01").first
    program.locator("summary").first.click()
    assert program.locator(".uniDocs a").count() >= 2
    assert program.locator("li").count() > 0
    page.select_option(".university:not(.programs) select",label="УрФУ")
    page.screenshot(path="catalog_rag/.local/resources.png",full_page=True)
    for width in [320,390,768,1366]:
        page.set_viewport_size({"width": width, "height": 840})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.get_by_text("← К обзору плана",exact=True).click()
    page.get_by_text("← К карте развития",exact=True).click()
    page.locator(".openPlan").nth(1).click()
    plan.locator(".planet").first.click()
    assert plan.locator(".lane").count() > 0
    assert not plan.locator(".tile[data-done=true]").count()
    assert not errors, errors
    print("OK")
    browser.close()
