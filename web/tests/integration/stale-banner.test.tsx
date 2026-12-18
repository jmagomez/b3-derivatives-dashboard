import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { StaleBanner } from '@/components/features/stale-banner';
import type { Summary } from '@/types/dashboard';
import summaryReal from '../fixtures/summary.json';

/**
 * Duas causas, dois diagnosticos.
 *
 * "A fonte parou" manda procurar o defeito na B3 ou na coleta. "A pagina nao
 * foi republicada" manda procurar na publicacao. Entre 07/11 e 18/12/2026 a
 * causa era a segunda -- o pipeline coletava e commitava todo dia util -- e
 * dizer a primeira teria mandado quem le para o lugar errado.
 */

const AGORA = new Date('2026-12-18T12:00:00Z');

function resumo(p: Partial<Summary> = {}): Summary {
  return {
    generated_at: '2026-12-18T09:17:53',
    generated_at_utc: '2026-12-18T09:17:55+00:00',
    last_date: '2026-12-17',
    items: [],
    frescor: {
      b3: { last_date: '2026-12-17', dias: 1, nome: 'contratos da B3', limite: 4 },
    },
    analytics_status: { ok: true, erro: null },
    ...p,
  };
}

describe('aviso de defasagem', () => {
  it('cala quando a página é de hoje e as fontes estão em dia', () => {
    const { container } = render(<StaleBanner summary={resumo()} agora={AGORA} />);
    expect(container).toBeEmptyDOMElement();
  });

  it('o bundle congelado de 07/11 é denunciado como publicação parada', () => {
    render(<StaleBanner summary={summaryReal as unknown as Summary} agora={AGORA} />);
    expect(screen.getByText(/não é republicada há 4\d dias/i)).toBeInTheDocument();
  });

  it('página de hoje com fonte parada acusa a FONTE, não a publicação', () => {
    render(
      <StaleBanner
        summary={resumo({
          frescor: {
            b3: { last_date: '2026-11-20', dias: 1, nome: 'contratos da B3', limite: 4 },
          },
        })}
        agora={AGORA}
      />,
    );
    expect(screen.getByText(/possivelmente defasados/i)).toBeInTheDocument();
    expect(screen.queryByText(/não é republicada/i)).not.toBeInTheDocument();
  });

  it('o número exibido é o recalculado, não o carimbado no build', () => {
    render(
      <StaleBanner
        summary={resumo({
          frescor: {
            b3: { last_date: '2026-11-06', dias: 1, nome: 'contratos da B3', limite: 4 },
          },
        })}
        agora={AGORA}
      />,
    );
    expect(screen.getByText(/\(42 dias\)/)).toBeInTheDocument();
  });
});
