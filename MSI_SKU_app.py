import streamlit as st
import asyncio
from playwright.async_api import async_playwright
import pandas as pd
import io

st.set_page_config(page_title="MSI SKU Scrapper", layout="wide")
st.title("💻 MSI Laptops SKU Scrapper (LOCAL Streamlit Version)")

# 輸入區
target_url = st.text_input("Enter MSI URL：", "https://au.msi.com/Laptops/Products")

async def run_full_process(url):
    results = []
    status = st.empty()
    progress = st.progress(0)
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False) # 讓你監看，有問題可手動幫忙滾動
        context = await browser.new_context(user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36")
        page = await context.new_page()
        page.set_default_timeout(60000)
        
        # --- 第一階段：自動掃描所有分頁連結 ---
        status.info("正在掃描產品連結，請稍候...")
        all_links = []
        await page.goto(url, wait_until="domcontentloaded")
        
        while True:
            await page.mouse.wheel(0, 2000)
            await asyncio.sleep(2)
            links = await page.eval_on_selector_all(".prod__link", "nodes => nodes.map(n => n.href)")
            all_links.extend(links)
            
            next_btn = page.locator("button i.icon-msi-next").locator("..")
            if await next_btn.count() > 0 and await next_btn.is_enabled():
                await next_btn.click()
                await asyncio.sleep(3)
            else:
                break
        
        unique_links = list(dict.fromkeys(all_links))
        status.success(f"連結收集完畢，共 {len(unique_links)} 個產品。開始進入規格頁...")
        
        # --- 第二階段：深度抓取所有 SKU ---
        for i, link in enumerate(unique_links):
            name = link.split('/')[-1]
            status.text(f"⏳ 處理中 ({i+1}/{len(unique_links)}): {name}")
            progress.progress((i + 1) / len(unique_links))
            
            try:
                await page.goto(link + "/Specification", wait_until="domcontentloaded")
                await page.mouse.wheel(0, 800)
                # 等待數據標籤出現
                await page.wait_for_function(
                    "() => document.querySelectorAll('span.h1').length > 0 && document.querySelector('span.h1').innerText.length > 0",
                    timeout=20000
                )
                skus = await page.eval_on_selector_all("span.h1", "nodes => nodes.map(n => n.innerText)")
                for sku in skus:
                    if sku.strip():
                        results.append({
                            "Product": name,
                            "SKU": sku.strip(),
                            "Is_AU": "Yes" if sku.strip().upper().endswith("AU") else "No",
                            "Link": link
                        })
            except:
                continue # 跳過載入失敗的

        await browser.close()
    return pd.DataFrame(results).drop_duplicates()

if st.button("🚀 Start scrapping"):
    if target_url:
        df = asyncio.run(run_full_process(target_url))
        st.write("### 抓取結果預覽：")
        st.dataframe(df, use_container_width=True)
        
        # 準備 Excel
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            df.to_excel(writer, index=False, sheet_name='MSI_SKU_Report')
        
        st.download_button(
            label="📥 Save as excel",
            data=output.getvalue(),
            file_name="msi_sku_complete_report.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )