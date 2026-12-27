import type { CurvaDI } from '@/types/dashboard';

export interface VerticeCurva {
  venc: string;
  /** Data do vencimento em ms UTC: posicao no eixo, proporcional ao prazo. */
  t: number;
  hoje: number | null;
  antes: number | null;
}

/**
 * Junta as duas curvas pelo vencimento, em ordem de VENCIMENTO.
 *
 * A ordem e o ponto: a uniao saia na ordem de chegada, e os contratos que so
 * existiam na curva antiga (F26 a Z26, ja vencidos) iam parar DEPOIS de F41 --
 * o grafico desenhava o trecho mais curto da curva antiga no prazo mais longo.
 */
export function unirCurvas(curva: CurvaDI): VerticeCurva[] {
  const porVenc = new Map<string, VerticeCurva>();
  const vertice = (venc: string, mat: string): VerticeCurva => {
    const v = porVenc.get(venc) ?? {
      venc,
      t: Date.parse(`${mat}T00:00:00Z`),
      hoje: null,
      antes: null,
    };
    porVenc.set(venc, v);
    return v;
  };
  for (const p of curva.curve) vertice(p.venc, p.mat).hoje = p.rate;
  for (const p of curva.curve_old) vertice(p.venc, p.mat).antes = p.rate;
  return [...porVenc.values()].sort((a, b) => a.t - b.t);
}

/**
 * So os vencimentos que a curva de hoje alcanca. Contrato vencido nao tem com o
 * que ser comparado: fica na tabela, fora do grafico.
 */
export function comparaveis(vertices: readonly VerticeCurva[]): VerticeCurva[] {
  const primeiro = vertices.find((v) => v.hoje !== null);
  return primeiro ? vertices.filter((v) => v.t >= primeiro.t) : [...vertices];
}

/** 1o de janeiro de cada ano dentro da curva. */
export function marcasDeAno(vertices: readonly VerticeCurva[]): number[] {
  const ini = vertices[0]?.t;
  const fim = vertices.at(-1)?.t;
  if (ini === undefined || fim === undefined) return [];
  const marcas: number[] = [];
  for (let ano = new Date(ini).getUTCFullYear(); Date.UTC(ano, 0, 1) <= fim; ano += 1) {
    const t = Date.UTC(ano, 0, 1);
    if (t >= ini) marcas.push(t);
  }
  return marcas;
}
