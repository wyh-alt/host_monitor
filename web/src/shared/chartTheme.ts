import { formatRate, formatTime } from "./format";

export const CHART_FONT = '"Public Sans", "Microsoft YaHei UI", "Microsoft YaHei", sans-serif';
export const CHART_MONO = '"IBM Plex Mono", Consolas, monospace';

export const PALETTE = [
  "#2563eb",
  "#0e9384",
  "#d97706",
  "#7c3aed",
  "#e11d48",
  "#0891b2",
  "#667085",
  "#c2410c"
];

export const axisLabel = {
  color: "#7c8b9f",
  fontSize: 11,
  fontFamily: CHART_FONT
};

export const splitLine = {
  lineStyle: { color: "#eef2f6", width: 1 }
};

export const axisLine = {
  lineStyle: { color: "#e6eaf0" }
};

export function tooltipBase(): any {
  return {
    trigger: "axis",
    backgroundColor: "#ffffff",
    borderColor: "#e6eaf0",
    borderWidth: 1,
    padding: [9, 12],
    textStyle: { color: "#101828", fontSize: 12, fontFamily: CHART_FONT },
    axisPointer: {
      type: "line",
      lineStyle: { color: "#98a2b3", width: 1, type: "solid" }
    },
    extraCssText: "box-shadow: 0 12px 28px rgba(16,24,40,.12); border-radius:8px;"
  };
}

export function timeAxis(range: string): any {
  const format = range === "7d" ? "{MM}-{dd}" : "{HH}:{mm}";
  return {
    type: "time",
    boundaryGap: false,
    axisLine,
    axisTick: { show: false },
    axisLabel: { ...axisLabel, formatter: format, hideOverlap: true },
    splitLine: { show: false }
  };
}

export function percentAxis(max = 100): any {
  return {
    type: "value",
    min: 0,
    max,
    interval: max === 100 ? 25 : undefined,
    axisLine: { show: false },
    axisTick: { show: false },
    axisLabel: { ...axisLabel, formatter: "{value}%" },
    splitLine
  };
}

export function niceCeil(value: number): number {
  if (!Number.isFinite(value) || value <= 0) return 1;
  const exponent = Math.floor(Math.log10(value));
  const base = Math.pow(10, exponent);
  const normalized = value / base;
  const step = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10;
  return step * base;
}

export function rateAxis(max?: number): any {
  const axis: any = {
    type: "value",
    min: 0,
    splitNumber: 5,
    axisLine: { show: false },
    axisTick: { show: false },
    axisLabel: {
      ...axisLabel,
      formatter: (value: number) => (value === 0 ? "0" : formatRate(value).replace("/s", ""))
    },
    splitLine
  };
  if (max) {
    axis.max = max;
    axis.interval = max / 5;
  }
  return axis;
}

export function legendBase(count: number): any {
  return {
    bottom: 0,
    left: 0,
    right: 0,
    type: "scroll",
    icon: "roundRect",
    itemWidth: 8,
    itemHeight: 8,
    itemGap: 14,
    pageIconColor: "#667085",
    pageIconInactiveColor: "#d3dae4",
    pageTextStyle: { color: "#98a2b3", fontSize: 10 },
    textStyle: { color: "#667085", fontSize: 11, fontFamily: CHART_FONT },
    show: count > 0
  };
}

export function lineSeries(
  name: string,
  data: [number, number][],
  color: string,
  options: { area?: boolean; width?: number } = {}
): any {
  return {
    name,
    type: "line",
    showSymbol: false,
    symbol: "circle",
    symbolSize: 4,
    smooth: 0.15,
    connectNulls: false,
    sampling: "lttb",
    lineStyle: { width: options.width ?? 1.6, color },
    itemStyle: { color, borderWidth: 0 },
    emphasis: { focus: "series", lineStyle: { width: 2.4 } },
    areaStyle: options.area ? { color: `${color}12` } : undefined,
    data
  };
}

export function emptyOption(message = "暂无数据"): any {
  return {
    title: {
      text: message,
      left: "center",
      top: "middle",
      textStyle: { color: "#98a2b3", fontSize: 12, fontWeight: 400, fontFamily: CHART_FONT }
    },
    xAxis: { show: false },
    yAxis: { show: false },
    series: []
  };
}

export function timeTooltipFormatter(unit: "%" | "rate" = "%"): (params: any[]) => string {
  return (params: any[]) => {
    if (!params || params.length === 0) return "";
    const time = formatTime(Math.round(params[0].value[0] / 1000));
    const rows = [...params]
      .sort((a, b) => Number(b.value[1]) - Number(a.value[1]))
      .slice(0, 12)
      .map((item) => {
        const value =
          unit === "rate" ? formatRate(Number(item.value[1])) : `${Number(item.value[1]).toFixed(1)}%`;
        return `<div class="ec-tip__row"><i style="background:${item.color}"></i><span class="ec-tip__name">${item.seriesName}</span><span class="ec-tip__value">${value}</span></div>`;
      })
      .join("");
    return `<div class="ec-tip"><div class="ec-tip__time">${time}</div>${rows}</div>`;
  };
}
