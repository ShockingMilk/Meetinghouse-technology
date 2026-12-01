document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-copy-target]");
    if (!button) return;

    const record = document.getElementById(button.dataset.copyTarget);
    if (!record) return;

    try {
        await navigator.clipboard.writeText(record.textContent);
        button.textContent = "Copied";
    } catch (_error) {
        const selection = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(record);
        selection.removeAllRanges();
        selection.addRange(range);
        button.textContent = "Select and copy";
    }
    window.setTimeout(() => { button.textContent = "Copy details"; }, 1800);
});

if (new URLSearchParams(window.location.search).get("auto_refresh") === "1") {
    window.setTimeout(() => window.location.reload(), 30000);
}
