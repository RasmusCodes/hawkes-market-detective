// Globals set by the bundle prelude and by the scripts the terminal loads at run time (Plotly, KaTeX).

/** import.meta.url of web/app/hmd.js: the data files are resolved against it, with its query string. */
declare const __HMD_URL: string;

/** The part of Plotly's API the terminal uses (plotly.js-dist-min from the CDN). */
interface PlotlyStatic {
  react(el: HTMLElement, data: object[], layout: object, config?: object): Promise<unknown>;
  purge(el: HTMLElement): void;
}

/** The part of KaTeX's API the terminal uses (from the CDN). */
interface KatexStatic {
  render(tex: string, el: HTMLElement, opts?: Record<string, unknown>): void;
}

interface Window {
  Plotly?: PlotlyStatic;
  katex?: KatexStatic;
}
