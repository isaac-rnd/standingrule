/* Every state of every demo is in the page already, printed by the real program when the site was built. This only shows the one that was chosen. */
{
  const show = (box, key) => {
    for (const x of box.querySelectorAll("[data-when]")) x.hidden = !x.dataset.when.split(" ").includes(key);
    box.dataset.is = key;
  };
  for (const box of document.querySelectorAll("[data-demo]")) {
    const all = [...box.querySelectorAll("input")];
    const read = () => {
      const one = all.find(x => x.type === "radio" && x.checked);
      show(box, one ? one.value : String(all.reduce((n, x) => n + (x.checked ? Number(x.value) : 0), 0)));
    };
    box.addEventListener("change", read);
    if (all.length) read();                                   // a browser may bring back an earlier choice
    for (const b of box.querySelectorAll("[data-go]")) b.addEventListener("click", () => {
      show(box, b.dataset.go);
      box.querySelector(`[data-go]:not([hidden])`)?.focus({ preventScroll: true });
      const sheet = box.querySelector(".cal:not([hidden]) .sheet");
      if (sheet) { sheet.style.animation = "none"; sheet.offsetWidth; sheet.style.animation = ""; }
    });
  }
  for (const b of document.querySelectorAll("[data-copy]")) {
    b.hidden = !navigator.clipboard;
    b.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(document.getElementById(b.dataset.copy).textContent.trim()); b.textContent = "Copied"; }
      catch { b.textContent = "Please select and copy it yourself"; }
    });
  }
}
