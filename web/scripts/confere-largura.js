/* global document */
/**
 * Abre o painel compilado num navegador de 375px e visita todas as abas.
 *
 * Existe porque nenhum dos outros testes enxerga layout (o jsdom nao desenha):
 * em 12/2026 a aba "Risco & retorno" pedia 947px, o celular encolhia a pagina
 * inteira para caber, e typecheck, lint, testes e deploy estavam verdes.
 *
 * Uso: depois de `npm run build`, com os JSON em dist/data (ver ci-painel.yml):
 *      npm install --no-save playwright && node scripts/confere-largura.js
 */
import { chromium } from 'playwright';
import { preview } from 'vite';

// O vite.config.ts so aplica o subdiretorio no build; o preview precisa dele.
const servidor = await preview({ base: '/b3-derivatives-dashboard/', preview: { port: 4173 } });
const navegador = await chromium.launch();
const falhas = [];

try {
  const pagina = await navegador.newPage({ viewport: { width: 375, height: 812 }, isMobile: true });
  pagina.on('pageerror', (e) => falhas.push(`erro na pagina: ${e.message}`));
  await pagina.goto(servidor.resolvedUrls.local[0]);
  const abas = pagina.getByRole('tab');
  await abas.first().waitFor();

  for (let i = 0; i < (await abas.count()); i++) {
    const nome = await abas.nth(i).innerText();
    await abas.nth(i).click();
    const painel = pagina.getByRole('tabpanel');
    await painel.waitFor();
    await pagina.waitForFunction(() => !document.querySelector('[aria-busy="true"]'));
    await pagina.waitForTimeout(500);

    const largura = await pagina.evaluate(() => document.documentElement.scrollWidth);
    const texto = (await painel.innerText()).trim();
    console.log(`${nome}: ${largura}px`);
    if (largura > 375) falhas.push(`"${nome}" pede ${largura}px numa tela de 375px`);
    if (!texto) falhas.push(`"${nome}" abriu vazia`);
  }
} finally {
  await navegador.close();
  await servidor.close();
}

if (falhas.length) {
  console.error(`::error::${falhas.join('; ')}`);
  process.exit(1);
}
console.log('Todas as abas cabem no celular.');
