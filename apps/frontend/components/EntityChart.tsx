import { useMemo } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from "recharts";

type EntityData = {
  entities: string[];
  tables: string[];
  reasoning?: string;
};

type Props = {
  data: EntityData;
  type?: "bar" | "pie";
};

const COLORS = ["#0088FE", "#00C49F", "#FFBB28", "#FF8042", "#8884d8", "#82ca9d", "#ffc658"];

export const EntityChart = ({ data, type = "bar" }: Props) => {
  const chartData = useMemo(() => {
    const entityCounts = data.entities.reduce((acc, entity) => {
      acc[entity] = (acc[entity] || 0) + 1;
      return acc;
    }, {} as Record<string, number>);

    return Object.entries(entityCounts).map(([name, count]) => ({
      name: name.length > 20 ? name.substring(0, 20) + "..." : name,
      count,
      fullName: name,
    }));
  }, [data.entities]);

  if (!chartData.length) {
    return (
      <div className="p-4 text-center text-gray-500">
        Нет данных для визуализации
      </div>
    );
  }

  if (type === "pie") {
    return (
      <div className="w-full h-96 flex items-center justify-center">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={chartData}
              cx="50%"
              cy="50%"
              labelLine={false}
              label={({ name, percent }: any) =>
                `${name.length > 15 ? name.substring(0, 15) + "..." : name}: ${(percent * 100).toFixed(0)}%`
              }
              outerRadius={100}
              fill="#8884d8"
              dataKey="count"
            >
              {chartData.map((entry, index) => (
                <Cell
                  key={`cell-${index}`}
                  fill={COLORS[index % COLORS.length]}
                />
              ))}
            </Pie>
            <Tooltip
              content={({ active, payload }: any) => {
                if (active && payload && payload.length) {
                  return (
                    <div className="bg-white p-3 border border-gray-300 rounded shadow-lg max-w-xs">
                      <p className="font-semibold text-sm break-words">{payload[0].payload.fullName}</p>
                      <p className="text-xs text-gray-600 mt-1">Упоминаний: {payload[0].value}</p>
                    </div>
                  );
                }
                return null;
              }}
            />
            <Legend wrapperStyle={{ fontSize: "11px", maxHeight: "100px", overflowY: "auto" }} />
          </PieChart>
        </ResponsiveContainer>
      </div>
    );
  }

  return (
    <div className="w-full">
      <div className="w-full overflow-x-auto overflow-y-hidden">
        <div style={{ minWidth: Math.max(800, chartData.length * 60) + "px", height: "400px" }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={chartData}
              margin={{ top: 20, right: 30, left: 20, bottom: 100 }}
            >
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis
                dataKey="name"
                angle={-45}
                textAnchor="end"
                height={100}
                interval={0}
                tick={{ fontSize: 11 }}
              />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip
                content={({ active, payload }: any) => {
                  if (active && payload && payload.length) {
                    return (
                      <div className="bg-white p-3 border border-gray-300 rounded shadow-lg max-w-xs">
                        <p className="font-semibold text-sm break-words">{payload[0].payload.fullName}</p>
                        <p className="text-xs text-gray-600 mt-1">Упоминаний: {payload[0].value}</p>
                      </div>
                    );
                  }
                  return null;
                }}
              />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              <Bar dataKey="count" fill="#8884d8" name="Упоминания" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
      {data.reasoning && (
        <div className="mt-4 p-3 bg-gray-50 rounded text-sm max-h-40 overflow-y-auto">
          <strong>Анализ:</strong> <span className="block mt-1">{data.reasoning}</span>
        </div>
      )}
    </div>
  );
};

export const TableDataChart = ({ tables }: { tables: string[] }) => {
  if (!tables.length) return null;

  return (
    <div className="mt-4 p-4 border border-gray-200 rounded max-h-96 overflow-y-auto">
      <h4 className="font-semibold mb-3 sticky top-0 bg-white pb-2">Табличные данные:</h4>
      <ul className="list-disc list-inside space-y-2 text-sm">
        {tables.map((item, idx) => (
          <li key={idx} className="break-words">{item}</li>
        ))}
      </ul>
    </div>
  );
};
