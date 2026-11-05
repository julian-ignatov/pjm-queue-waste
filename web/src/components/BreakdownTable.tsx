type Row = { n: number; withdrawn_gw: number; gw_years: number };

const whole = (value: number) => value.toLocaleString("en-US", { maximumFractionDigits: 0 });

export function BreakdownTable<T extends Row>({
  label,
  rows,
  name,
}: {
  label: string;
  rows: T[];
  name: (row: T) => string | number;
}) {
  return (
    <table className="w-full text-sm">
      <thead className="text-left text-xs text-muted">
        <tr>
          <th className="pb-2 font-medium">{label}</th>
          <th className="pb-2 pl-2 text-right font-medium whitespace-nowrap">Projects</th>
          <th className="pb-2 pl-2 text-right font-medium whitespace-nowrap">GW</th>
          <th className="pb-2 pl-2 text-right font-medium whitespace-nowrap">GW-years</th>
        </tr>
      </thead>
      <tbody className="tabular-nums">
        {rows.map((row) => (
          <tr key={name(row)} className="border-t border-line">
            <td className="py-1.5 whitespace-nowrap">{name(row)}</td>
            <td className="py-1.5 pl-2 text-right">{whole(row.n)}</td>
            <td className="py-1.5 pl-2 text-right">{whole(row.withdrawn_gw)}</td>
            <td className="py-1.5 pl-2 text-right">{whole(row.gw_years)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
