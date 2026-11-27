declare module "react-plotly.js" {
  import * as React from "react";

  export interface Figure {
    data: Record<string, unknown>[];
    layout: Record<string, unknown>;
    frames?: Record<string, unknown>[] | null;
  }

  export interface PlotParams {
    data: Record<string, unknown>[];
    layout: Record<string, unknown>;
    config?: Record<string, unknown>;
    style?: React.CSSProperties;
    className?: string;
    useResizeHandler?: boolean;
    onInitialized?: (figure: Figure, graphDiv: HTMLElement) => void;
    onUpdate?: (figure: Figure, graphDiv: HTMLElement) => void;
    onPurge?: (figure: Figure, graphDiv: HTMLElement) => void;
    onError?: (err: Error) => void;
  }
  export default class Plot extends React.Component<PlotParams> {}
}
