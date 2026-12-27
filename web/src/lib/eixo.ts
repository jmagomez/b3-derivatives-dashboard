/**
 * Eixos dos graficos. Funcoes puras: decidem ONDE marcar e quantas casas
 * escrever, nunca mexem no dado.
 */
import { data as fmtData } from './formatters';

export interface Escala {
  dominio: [number, number];
  marcas: number[];
  /** Casas decimais que o passo exige: passo 0,5 -> 1; passo 5.000 -> 0. */
  casas: number;
}

/**
 * Marcas em numeros redondos (passo 1, 2 ou 5 vezes potencia de dez) que
 * cobrem a serie inteira.
 *
 * O dominio era `['dataMin', 'dataMax']`: a linha encostava nas bordas e as
 * marcas saiam do proprio dado -- "2.237,40", "3.737,40", "5.237,40" no
 * S&P 500, um eixo que ninguem consegue ler de relance.
 */
export function escala(valores: readonly number[], intervalos = 4): Escala {
  const min = Math.min(...valores);
  const max = Math.max(...valores);
  // Serie constante: abre uma faixa simbolica, para nao dividir por zero.
  const amplitude = max - min || Math.abs(max) || 1;
  const bruto = amplitude / intervalos;
  const potencia = 10 ** Math.floor(Math.log10(bruto));
  const passo = ([1, 2, 5, 10].find((m) => m * potencia >= bruto) ?? 10) * potencia;
  const casas = Math.max(0, -Math.floor(Math.log10(passo) + 1e-9));
  const de = Math.floor(min / passo + 1e-9);
  const ate = Math.max(Math.ceil(max / passo - 1e-9), de + 1);
  // Multiplica pelo indice, em vez de somar o passo: somar 0,1 dez vezes nao da 1.
  const marcas = Array.from({ length: ate - de + 1 }, (_, i) =>
    Number(((de + i) * passo).toFixed(casas)),
  );
  return { dominio: [marcas[0] ?? min, marcas.at(-1) ?? max], marcas, casas };
}

/** Acima disto, dia e mes se repetem ou confundem: o eixo passa a mostrar o ano. */
const DIAS_SEM_ANO = 300;

/**
 * Rotulo de data do eixo. Serie curta: dd/mm. Serie longa: mm/aaaa -- um grafico
 * de sete anos marcado "07/01, 24/05, 03/10" nao diz de que ano e nenhum ponto.
 */
export function rotuloDeData(
  de: string | undefined,
  ate: string | undefined,
): (iso: string) => string {
  const dias =
    de && ate ? (Date.parse(`${ate}T00:00:00Z`) - Date.parse(`${de}T00:00:00Z`)) / 86_400_000 : 0;
  return dias > DIAS_SEM_ANO ? (iso) => fmtData(iso).slice(3) : (iso) => fmtData(iso).slice(0, 5);
}
