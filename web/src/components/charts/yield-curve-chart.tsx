import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { CurvaDI } from '@/types/dashboard';
import { ChartContainer } from './chart-container';
import { ChartDataTable } from './chart-data-table';
import { numero, data as fmtData } from '@/lib/formatters';
import { escala } from '@/lib/eixo';
import { comparaveis, marcasDeAno, unirCurvas, type VerticeCurva } from '@/lib/curva';

const EIXO = 'hsl(var(--muted))';
const GRADE = 'hsl(var(--border))';

export function YieldCurveChart({ curva }: { curva: CurvaDI }) {
  const vertices = unirCurvas(curva);
  const dados = comparaveis(vertices);
  const eixoY = escala(dados.flatMap((d) => [d.hoje, d.antes].filter((v) => v !== null)));
  const temAntiga = curva.curve_old.length > 0;

  // Conta os vencimentos da curva DE HOJE, nao da uniao com a antiga: quem
  // ouve a descricao quer saber o tamanho da curva vigente.
  const descricao =
    `Curva de juros do DI em ${fmtData(curva.ref)}, com ${curva.curve.length} vencimentos, ` +
    `de ${curva.curve[0]?.venc ?? '—'} a ${curva.curve.at(-1)?.venc ?? '—'}. ` +
    (temAntiga
      ? `Comparada com a curva de ${fmtData(curva.ref_old)}, em linha tracejada.`
      : 'Sem curva de comparação disponível.');

  return (
    <ChartContainer
      titulo="Curva de juros (DI)"
      nota={
        temAntiga
          ? `taxa por vencimento · linha tracejada: os mesmos vencimentos em ${fmtData(curva.ref_old)}`
          : 'taxa por vencimento'
      }
      descricao={descricao}
      tabela={
        <ChartDataTable
          titulo="Curva de juros do DI por vencimento"
          colunas={[
            { chave: 'venc', rotulo: 'Vencimento' },
            { chave: 'hoje', rotulo: `% a.a. (${fmtData(curva.ref)})` },
            { chave: 'antes', rotulo: temAntiga ? `% a.a. (${fmtData(curva.ref_old)})` : '—' },
          ]}
          linhas={vertices.map((d) => ({
            venc: d.venc,
            hoje: d.hoje === null ? null : numero(d.hoje),
            antes: d.antes === null ? null : numero(d.antes),
          }))}
        />
      }
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={dados} margin={{ top: 4, right: 8, bottom: 0, left: -12 }}>
          <CartesianGrid stroke={GRADE} strokeDasharray="3 3" vertical={false} />
          <XAxis
            dataKey="t"
            type="number"
            scale="time"
            domain={['dataMin', 'dataMax']}
            ticks={marcasDeAno(dados)}
            tickFormatter={(t: number) => String(new Date(t).getUTCFullYear())}
            tick={{ fill: EIXO, fontSize: 11 }}
            tickLine={false}
            axisLine={false}
            minTickGap={24}
          />
          <YAxis
            tick={{ fill: EIXO, fontSize: 11 }}
            tickLine={false}
            axisLine={false}
            domain={eixoY.dominio}
            ticks={eixoY.marcas}
            tickFormatter={(v: number) => numero(v, eixoY.casas)}
          />
          <Tooltip
            contentStyle={{
              background: 'hsl(var(--surface))',
              border: '1px solid hsl(var(--border))',
              borderRadius: 8,
              fontSize: 12,
            }}
            labelStyle={{ color: 'hsl(var(--fg))' }}
            labelFormatter={(_, pontos) => {
              const p = pontos[0]?.payload as VerticeCurva | undefined;
              return p ? `Vencimento ${p.venc}` : '';
            }}
            // O tipo de `value` no Recharts e ValueType (number|string|array):
            // estreitar aqui, em vez de forcar cast, mantem o typecheck honesto.
            formatter={(v, nome) => [typeof v === 'number' ? `${numero(v)}% a.a.` : '—', nome]}
          />
          {/* connectNulls: um null aqui e vencimento que a OUTRA curva tem e esta
              nao, consequencia da uniao, e nao cotacao faltando. Sem ligar, a curva
              antiga virava pedacos soltos e os vertices isolados sumiam. */}
          {temAntiga && (
            <Line
              type="monotone"
              dataKey="antes"
              name={fmtData(curva.ref_old)}
              stroke={EIXO}
              strokeDasharray="4 3"
              strokeWidth={1.5}
              dot={false}
              connectNulls
              isAnimationActive={false}
            />
          )}
          <Line
            type="monotone"
            dataKey="hoje"
            name={fmtData(curva.ref)}
            stroke="hsl(var(--accent))"
            strokeWidth={2}
            dot={{ r: 2 }}
            connectNulls
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </ChartContainer>
  );
}
