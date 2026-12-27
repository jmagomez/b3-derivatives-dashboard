import { describe, expect, it } from 'vitest';
import { escala, rotuloDeData } from '@/lib/eixo';

describe('escala', () => {
  it('marca numeros redondos e cobre a serie inteira', () => {
    // S&P 500 desde 2020: o eixo antigo marcava 2.237,40 / 3.737,40 / 5.237,40.
    expect(escala([2237.4, 7818.93])).toEqual({
      dominio: [2000, 8000],
      marcas: [2000, 4000, 6000, 8000],
      casas: 0,
    });
  });
  it('passo fracionario leva as casas que precisa, sem residuo binario', () => {
    expect(escala([12.73, 14.84])).toEqual({
      dominio: [12, 15],
      marcas: [12, 13, 14, 15],
      casas: 0,
    });
    expect(escala([13.262, 13.836])).toEqual({
      dominio: [13.2, 14],
      marcas: [13.2, 13.4, 13.6, 13.8, 14],
      casas: 1,
    });
  });
  it('aceita negativo (WTI de 04/2020) e serie constante', () => {
    const wti = escala([-36.98, 123.64]);
    expect(wti.dominio[0]).toBeLessThanOrEqual(-36.98);
    expect(wti.dominio[1]).toBeGreaterThanOrEqual(123.64);
    expect(wti.marcas).toContain(0);
    for (const v of [0, 5, -5]) {
      const { dominio } = escala([v, v]);
      expect(dominio[0]).toBeLessThan(dominio[1]);
    }
  });
});

describe('rotuloDeData', () => {
  it('serie curta mostra o dia; serie longa mostra o ano', () => {
    expect(rotuloDeData('2026-09-23', '2026-12-23')('2026-10-05')).toBe('05/10');
    expect(rotuloDeData('2020-01-02', '2026-12-23')('2022-10-03')).toBe('10/2022');
  });
});
