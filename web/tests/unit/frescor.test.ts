import { describe, expect, it } from 'vitest';
import {
  diasDesde,
  fontesAtrasadas,
  geradoEm,
  idadeDaPublicacao,
  publicacaoTravada,
  LIMITE_PUBLICACAO_DIAS,
} from '@/lib/frescor';
import type { Frescor } from '@/types/dashboard';
import summaryReal from '../fixtures/summary.json';

/**
 * O defeito que estes testes travam e o que aconteceu entre 07/11 e
 * 18/12/2026: o dashboard no ar servia o bundle de 07/11 e continuava
 * afirmando "contratos da B3: 1 dia", porque lia o `dias` carimbado no build.
 * O aviso de defasagem nunca aparecia justamente no caso em que mais
 * importava.
 */

const AGORA = new Date('2026-12-18T12:00:00Z');

function fonte(p: Partial<Frescor> = {}): Record<string, Frescor> {
  return {
    b3: { last_date: '2026-11-06', dias: 1, nome: 'contratos da B3', limite: 4, ...p },
  };
}

describe('diasDesde', () => {
  it('conta dias corridos até a data de hoje', () => {
    expect(diasDesde('2026-12-17', AGORA)).toBe(1);
    expect(diasDesde('2026-11-06', AGORA)).toBe(42);
  });

  it('data no futuro não vira idade negativa', () => {
    expect(diasDesde('2026-12-31', AGORA)).toBe(0);
  });

  it('data ilegível devolve null em vez de NaN', () => {
    expect(diasDesde('ontem', AGORA)).toBeNull();
  });
});

describe('fontesAtrasadas', () => {
  it('ignora o `dias` congelado do payload e mede contra o relógio', () => {
    // O payload diz 1 dia; a observação é de 06/11 e hoje é 18/12.
    const atrasadas = fontesAtrasadas(fonte(), AGORA);
    expect(atrasadas[0]?.dias).toBe(42);
  });

  it('nunca se declara mais atualizado do que o produtor disse', () => {
    // Relógio do leitor atrasado: o recalculado daria 0, o payload diz 9.
    const atrasadas = fontesAtrasadas(fonte({ last_date: '2026-12-18', dias: 9 }), AGORA);
    expect(atrasadas[0]?.dias).toBe(9);
  });

  it('fonte dentro do limite não aparece', () => {
    expect(fontesAtrasadas(fonte({ last_date: '2026-12-17' }), AGORA)).toEqual([]);
  });

  it('respeita o limite declarado por fonte', () => {
    // EIA tolera 12 dias: 10 dias não é atraso para ela, seria para a B3.
    const frescor = {
      eia: { last_date: '2026-12-08', dias: 10, nome: 'petróleo (EIA)', limite: 12 },
      b3: { last_date: '2026-12-08', dias: 10, nome: 'contratos da B3', limite: 4 },
    };
    expect(fontesAtrasadas(frescor, AGORA).map((f) => f.chave)).toEqual(['b3']);
  });
});

describe('idade da publicação', () => {
  it('lê o carimbo com fuso', () => {
    expect(
      idadeDaPublicacao({ generated_at: '', generated_at_utc: '2026-12-16T09:00:00+00:00' }, AGORA),
    ).toBe(2);
  });

  it('carimbo ingênuo é lido como UTC, não como NaN', () => {
    expect(idadeDaPublicacao({ generated_at: '2026-12-16T09:00:00' }, AGORA)).toBe(2);
  });

  it('sem carimbo legível, devolve null', () => {
    expect(idadeDaPublicacao({ generated_at: 'ontem de manhã' }, AGORA)).toBeNull();
  });
});

describe('publicação travada', () => {
  it('o bundle real de 07/11 é denunciado em 18/12', () => {
    const travada = publicacaoTravada(summaryReal, AGORA);
    expect(travada?.dias).toBeGreaterThan(40);
  });

  it('publicação de ontem não dispara aviso', () => {
    expect(publicacaoTravada({ generated_at: '2026-12-17T09:00:00' }, AGORA)).toBeNull();
  });

  it('o limite tolera um feriado prolongado sem pregão', () => {
    // O pipeline só republica quando há dado novo; o limite precisa caber uma
    // emenda de feriado sem acusar defeito que não existe.
    expect(LIMITE_PUBLICACAO_DIAS).toBeGreaterThanOrEqual(5);
    expect(publicacaoTravada({ generated_at: '2026-12-13T09:00:00' }, AGORA)).toBeNull();
  });
});

describe('geradoEm', () => {
  it('mostra a hora de Brasília, e não a data UTC do dia seguinte', () => {
    const texto = geradoEm({
      generated_at: '2026-12-24T00:12:00',
      generated_at_utc: '2026-12-24T00:12:05+00:00',
    });
    expect(texto).toBe('23/12/2026, 21:12 (Brasília)');
  });

  it('sem carimbo legível não inventa data', () => {
    expect(geradoEm({ generated_at: 'x' })).toBeNull();
  });
});
