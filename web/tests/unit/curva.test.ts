import { describe, expect, it } from 'vitest';
import type { CurvaDI } from '@/types/dashboard';
import { comparaveis, marcasDeAno, unirCurvas } from '@/lib/curva';
import curvaReal from '../fixtures/di_curve.json';

const curva: CurvaDI = {
  ref: '2026-12-23',
  curve: [
    { venc: 'F27', mat: '2027-01-01', rate: 13.654 },
    { venc: 'K27', mat: '2027-05-01', rate: 13.651 },
    { venc: 'F28', mat: '2028-01-01', rate: 13.488 },
  ],
  ref_old: '2025-12-23',
  curve_old: [
    { venc: 'Z26', mat: '2026-12-01', rate: 13.953 },
    { venc: 'F27', mat: '2027-01-01', rate: 13.836 },
    { venc: 'N27', mat: '2027-07-01', rate: 13.425 },
    { venc: 'F28', mat: '2028-01-01', rate: 13.262 },
  ],
};

describe('unirCurvas', () => {
  it('ordena por vencimento: contrato vencido nao vai para o fim da curva', () => {
    expect(unirCurvas(curva).map((v) => v.venc)).toEqual(['Z26', 'F27', 'K27', 'N27', 'F28']);
  });
  it('mantem os dois valores do mesmo vencimento e null onde so ha um', () => {
    const [z26, f27, k27] = unirCurvas(curva);
    expect(z26).toMatchObject({ hoje: null, antes: 13.953 });
    expect(f27).toMatchObject({ hoje: 13.654, antes: 13.836 });
    expect(k27).toMatchObject({ hoje: 13.651, antes: null });
  });
  it('com a curva real, o eixo e estritamente crescente', () => {
    const t = unirCurvas(curvaReal as CurvaDI).map((v) => v.t);
    expect(t.every((x, i) => i === 0 || x > (t[i - 1] ?? 0))).toBe(true);
  });
});

describe('comparaveis e marcasDeAno', () => {
  it('o grafico comeca no primeiro vencimento de hoje', () => {
    expect(comparaveis(unirCurvas(curva)).map((v) => v.venc)).toEqual(['F27', 'K27', 'N27', 'F28']);
  });
  it('marca janeiro de cada ano', () => {
    expect(marcasDeAno(unirCurvas(curva))).toEqual([Date.UTC(2027, 0, 1), Date.UTC(2028, 0, 1)]);
  });
});
