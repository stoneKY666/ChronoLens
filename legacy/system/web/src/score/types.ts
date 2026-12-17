export type CameraCue = {
  lon: number;
  lat: number;
  alt: number;
  lookLon?: number;
  lookLat?: number;
  duration?: number;
};

export type Focus = {
  places?: string[];
  persons?: string[];
  routes?: string[];
  events?: string[];
};

export type Beat = {
  t: number;
  speaker: string;
  say: string;
  cite: string[];
  camera?: CameraCue;
  focus?: Focus;
  fx?: "ink" | "gold" | "cut" | "none";
  reveal?: number;
};

export type Act = {
  id: string;
  title: string;
  subtitle?: string;
  years: [number, number];
  scene: "plain" | "river" | "relief" | "court" | "memorial";
  branch?: {
    id: string;
    prompt: string;
    options: { id: string; label: string; camera?: CameraCue; emphasis?: string[] }[];
  };
  beats: Beat[];
};

export type Claim = {
  id: string;
  text: string;
  cites: (
    | { kind: "structured"; source: string; table: string; pk: Record<string, string | number>; fields?: Record<string, unknown> }
    | { kind: "textual"; source: string; juan?: string; quote: string; quote_anchor?: string; anchor?: string }
  )[];
};

export type Place = {
  name: string;
  modern?: string;
  lon: number;
  lat: number;
  addr_id?: number | null;
};

export type Lesson = {
  meta: {
    person: string;
    person_id?: number | null;
    audience: string;
    minutes: number;
    theme?: string;
    schema_version: string;
    model?: string;
    generated?: string;
    license?: string;
  };
  places: Record<string, Place>;
  persons?: Record<string, { name: string; person_id?: number | null; role: string }>;
  routes?: Record<string, { places: string[]; tone?: "ink" | "gold" | "cut" }>;
  acts: Act[];
  claims: Record<string, Claim>;
};

export type BeatRef = {
  gi: number; // global beat index
  actIndex: number;
  beatIndex: number;
  act: Act;
  beat: Beat;
  t0: number; // global start seconds
};
