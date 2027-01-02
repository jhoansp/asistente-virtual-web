const { chromium } = require("playwright-core");
(async () => {
  const b = await chromium.launch({ executablePath: "/usr/bin/google-chrome" }); const p = await b.newPage();
  const errores = []; p.on("pageerror", (e) => errores.push(e.message));
  await p.goto("https://jhoansp.github.io/asistente-virtual-web/");
  await p.waitForSelector("body[data-listo='1']", { timeout: 40000 });
  for (const t of ["¿Cuál es la capital de Francia?", "¿y la de Perú?", "quien es el presidente", "quien es messi", "¿y cristiano ronaldo?", "cuantos años tiene messi",
    "que es mercurio", "que significa efímero", "cual es el rio mas largo del mundo", "por que el cielo es azul", "que es el bitcoin", "precio del bitcoin", "cuentame un chiste", "clima en Quito"]) {
    const n = await p.locator(".mensaje.bot:not(.pensando)").count();
    await p.fill("#entrada", t); await p.click("#enviar");
    await p.waitForFunction((n) => document.querySelectorAll(".mensaje.bot:not(.pensando)").length > n, n, { timeout: 30000 });
    const m = p.locator(".mensaje.bot:not(.pensando)").last();
    console.log("> " + t + "\n" + (await m.innerText()).replace(/\n+/g, " | ").slice(0, 330)); await p.waitForTimeout(800);
  }
  console.log("errores JS: " + errores.length); await b.close();
})();
