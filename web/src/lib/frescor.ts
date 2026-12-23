import type { Frescor } from '@/types/dashboard';

/**
 * Defasagem medida no NAVEGADOR, contra o relogio de quem le.
 *
 * O payload traz `frescor[fonte].dias`, calculado por build_site.py no momento
 * em que o JSON foi gerado. Enquanto a pagina e republicada todo dia util,
 * esse numero e verdadeiro. Quando a publicacao trava, ele congela junto: em
 * 18/12/2026 o dashboard no ar servia o bundle de 07/11 e continuava
 * afirmando "contratos da B3: 1 dia" -- 41 dias depois, com a mesma
 * conviccao. O aviso de defasagem nunca aparecia exatamente no caso em que
 * mais importava, porque ele dependia de um numero que envelhecia junto com a
 * pagina que ele deveria denunciar.
 *
 * Aqui a idade e recalculada a partir da DATA da ultima observacao, que e um
 * fato, contra `agora`. O numero do payload entra so como piso: se o relogio
 * do leitor estiver atrasado, nunca afirmamos estar mais atualizados do que o
 * proprio produtor disse.
 */

const MS_POR_DIA = 86_400_000;

/**
 * Idade da PUBLICACAO a partir da qual a pagina se declara suspeita.
 *
 * Cinco dias corridos cobrem um feriado prolongado sem pregao (o pipeline so
 * republica quando ha dado novo) e ficam bem abaixo do caso real de 41 dias.
 */
export const LIMITE_PUBLICACAO_DIAS = 5;

/** Dias corridos entre uma data ISO (AAAA-MM-DD) e `agora`. */
export function diasDesde(iso: string, agora: Date): number | null {
  const t = Date.parse(`${iso}T00:00:00Z`);
  if (Number.isNaN(t)) return null;
  const hoje = Date.UTC(agora.getUTCFullYear(), agora.getUTCMonth(), agora.getUTCDate());
  return Math.max(0, Math.round((hoje - t) / MS_POR_DIA));
}

export interface FonteAtrasada {
  chave: string;
  nome: string;
  last_date: string;
  /** Recalculado agora; nunca menor que o `dias` gravado no payload. */
  dias: number;
  limite: number;
}

/** Fontes cuja ultima observacao passou do limite declarado por fontes.py. */
export function fontesAtrasadas(
  frescor: Record<string, Frescor>,
  agora: Date = new Date(),
): FonteAtrasada[] {
  return Object.entries(frescor)
    .map(([chave, f]) => {
      const recalculado = diasDesde(f.last_date, agora);
      return {
        chave,
        nome: f.nome,
        last_date: f.last_date,
        dias: recalculado === null ? f.dias : Math.max(f.dias, recalculado),
        limite: f.limite,
      };
    })
    .filter((f) => f.dias > f.limite)
    .sort((a, b) => a.chave.localeCompare(b.chave));
}

function instanteDaGeracao(summary: {
  generated_at: string;
  generated_at_utc?: string | undefined;
}): number | null {
  const bruto = summary.generated_at_utc ?? summary.generated_at;
  if (!bruto) return null;
  const comFuso = /[Z+]|[+-]\d{2}:\d{2}$/.test(bruto) ? bruto : `${bruto}Z`;
  const t = Date.parse(comFuso);
  return Number.isNaN(t) ? null : t;
}

/**
 * "23/12/2026, 21:12 (Brasília)". O rodape mostrava o instante cru, em UTC e sem
 * dizer o fuso: a rodada das 21h aparecia com a data do dia seguinte.
 */
export function geradoEm(summary: {
  generated_at: string;
  generated_at_utc?: string | undefined;
}): string | null {
  const t = instanteDaGeracao(summary);
  if (t === null) return null;
  const texto = new Intl.DateTimeFormat('pt-BR', {
    timeZone: 'America/Sao_Paulo',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(t);
  return `${texto} (Brasília)`;
}

/**
 * Ha quantos dias este bundle foi gerado, ou `null` se o carimbo nao for lido.
 *
 * Prefere `generated_at_utc`, que carrega fuso. `generated_at` e ingenuo (sai
 * de `datetime.now()` no runner) e e interpretado como UTC: o erro de algumas
 * horas nao muda nada contra um limite de dias.
 */
export function idadeDaPublicacao(
  summary: { generated_at: string; generated_at_utc?: string | undefined },
  agora: Date = new Date(),
): number | null {
  const t = instanteDaGeracao(summary);
  if (t === null) return null;
  return Math.max(0, Math.floor((agora.getTime() - t) / MS_POR_DIA));
}

/**
 * Publicacao travada: a pagina no ar e velha, independentemente das fontes.
 *
 * Separar isto de "a fonte parou" nao e preciosismo. Sao causas diferentes e
 * levam a acoes diferentes: fonte parada e problema da B3 ou da coleta;
 * publicacao travada e o pipeline funcionando e o site nao recebendo o
 * resultado -- foi o que aconteceu entre 07/11 e 18/12/2026. Dizer "a B3 esta
 * parada ha 41 dias" naquele periodo teria sido falso, e mandaria quem le
 * procurar o defeito no lugar errado.
 */
export function publicacaoTravada(
  summary: { generated_at: string; generated_at_utc?: string | undefined },
  agora: Date = new Date(),
): { dias: number } | null {
  const dias = idadeDaPublicacao(summary, agora);
  return dias !== null && dias > LIMITE_PUBLICACAO_DIAS ? { dias } : null;
}
