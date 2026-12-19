import { AlertTriangle, CloudOff } from 'lucide-react';
import type { Summary } from '@/types/dashboard';
import { data as fmtData } from '@/lib/formatters';
import { fontesAtrasadas, publicacaoTravada } from '@/lib/frescor';

/**
 * Aviso de fonte parada e de pagina nao republicada.
 *
 * Sao duas causas distintas para o mesmo sintoma -- numero velho na tela -- e
 * o diagnostico muda de lugar conforme qual delas seja:
 *
 *   fonte parada       a coleta nao traz dado novo. Problema na origem (B3,
 *                      BCB, EIA, Yahoo) ou no pipeline.
 *   publicacao travada o pipeline esta coletando e commitando, e o site nao
 *                      recebe o resultado. Foi o que houve entre 07/11 e
 *                      18/12/2026: o painel no ar servia o bundle de 07/11
 *                      enquanto o repositorio tinha dado de 17/12.
 *
 * As idades sao recalculadas no navegador (ver lib/frescor.ts). A versao
 * anterior lia `frescor[fonte].dias` direto do payload, que e carimbado no
 * build: com a publicacao travada, o numero congelava em "1 dia" e o aviso
 * nunca aparecia.
 */
export function StaleBanner({ summary, agora }: { summary: Summary; agora?: Date }) {
  const quando = agora ?? new Date();
  const travada = publicacaoTravada(summary, quando);
  const atrasadas = fontesAtrasadas(summary.frescor, quando);

  if (!travada && atrasadas.length === 0) return null;

  return (
    <div className="flex flex-col gap-3">
      {travada && (
        <div
          role="alert"
          className="flex gap-2 rounded-xl border border-warn/40 bg-warn/10 p-3 text-sm"
        >
          <CloudOff aria-hidden className="mt-0.5 h-4 w-4 shrink-0 text-warn" />
          <div>
            <strong className="font-semibold">
              Esta página não é republicada há {travada.dias} dias.
            </strong>{' '}
            O último fechamento processado pelo pipeline pode ser mais recente do que o exibido
            aqui.
            <p className="mt-1 text-muted">
              Os números abaixo são os do bundle publicado em {fmtData(summary.last_date)}. A coleta
              roda todo dia útil e versiona o resultado no repositório — se ela estiver em dia, o
              que falhou foi a publicação, não o dado.
            </p>
          </div>
        </div>
      )}

      {atrasadas.length > 0 && (
        <div
          role="alert"
          className="flex gap-2 rounded-xl border border-warn/40 bg-warn/10 p-3 text-sm"
        >
          <AlertTriangle aria-hidden className="mt-0.5 h-4 w-4 shrink-0 text-warn" />
          <div>
            <strong className="font-semibold">Dados possivelmente defasados.</strong>{' '}
            {atrasadas.map((f, i) => (
              <span key={f.chave}>
                {i > 0 && ' · '}
                <b>{f.nome}</b> parado em {fmtData(f.last_date)} ({f.dias} dias)
              </span>
            ))}
            <p className="mt-1 text-muted">
              Os números abaixo são o último fechamento disponível de cada fonte, não o de hoje.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
