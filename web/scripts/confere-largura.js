/* global document */
/**
 * Abre o painel compilado nas larguras de celular e de tablet e visita todas
 * as abas.
 *
 * Existe porque nenhum dos outros testes enxerga layout (o jsdom nao desenha):
 * em 12/2026 a aba "Risco & retorno" pedia 947px, o celular encolhia a pagina
 * inteira para caber, e typecheck, lint, testes e deploy estavam verdes. Em
 * 768px, onde o Resumo passa a tres colunas, a variacao saia do cartao.
 *
 * Uso: depois de `npm run build`, com os JSON em dist/data (ver ci-painel.yml):
 *      npm install --no-save playwright && node scripts/confere-largura.js
 */
import { chromium } from 'playwright';
import { preview } from 'vite';

const LARGURAS = [360, 768];

// O vite.config.ts so aplica o subdiretorio no build; o preview precisa dele.
const servidor = await preview({ base: '/b3-derivatives-dashboard/', preview: { port: 4173 } });
const navegador = await chromium.launch();
const falhas = [];

async function percorre(pagina, tela) {
  await pagina.setViewportSize({ width: tela, height: 812 });
  await pagina.goto(servidor.resolvedUrls.local[0]);
  const abas = pagina.getByRole('tab');
  await abas.first().waitFor();

  const sobra = await pagina.getByRole('tablist').evaluate((e) => e.scrollHeight - e.clientHeight);
  if (sobra > 0) falhas.push(`a barra de abas rola na vertical (${sobra}px) em ${tela}px`);

  for (let i = 0; i < (await abas.count()); i++) {
    const nome = await abas.nth(i).innerText();
    await abas.nth(i).click();
    const painel = pagina.getByRole('tabpanel');
    await painel.waitFor();
    await pagina.waitForFunction(() => !document.querySelector('[aria-busy="true"]'));
    await pagina.waitForTimeout(500);

    const largura = await pagina.evaluate(() => document.documentElement.scrollWidth);
    const texto = (await painel.innerText()).trim();
    console.log(`${tela}px, ${nome}: ${largura}px`);
    if (largura > tela) falhas.push(`"${nome}" pede ${largura}px numa tela de ${tela}px`);
    if (!texto) falhas.push(`"${nome}" abriu vazia`);
  }
}

try {
  const pagina = await navegador.newPage({ isMobile: true });
  pagina.on('pageerror', (e) => falhas.push(`erro na pagina: ${e.message}`));
  for (const tela of LARGURAS) await percorre(pagina, tela);
} finally {
  await navegador.close();
  await servidor.close();
}

if (falhas.length) {
  console.error(`::error::${falhas.join('; ')}`);
  process.exit(1);
}
console.log('Todas as abas cabem na tela.');
