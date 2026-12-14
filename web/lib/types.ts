/** schemas/post_generation.schema.json の Quiz に対応する。 */
export type Quiz = {
  question: string;
  choices: string[];
  answer_index: number;
  explanation: string;
};

export type PostStyle = "surprise" | "question" | "tips" | "quiz";

/** feed_posts ビューの 1 行。 */
export type FeedPost = {
  id: string;
  material_id: string;
  knowledge_item_id: string;
  style: PostStyle;
  body: string;
  detail: string;
  quiz: Quiz | null;
  page_refs: number[];
  created_at: string;
  topics: string[];
  importance: number;
  material_title: string;
  account_name: string | null;
  account_avatar_seed: string | null;
};

export type ReactionKind = "like" | "bookmark" | "not_interested";

export type Reaction = {
  post_id: string;
  kind: ReactionKind;
  created_at: string;
};

export const SPEAKERS = ["zundamon", "metan"] as const;
export type Speaker = (typeof SPEAKERS)[number];

/** schemas/episode.schema.json の Episode に対応する。 */
export type Episode = {
  title: string;
  scenes: { type: "dialogue"; heading: string; lines: { speaker: Speaker; text: string }[] }[];
};

/** 音声タスクが書く、セリフごとの開始・終了の秒数（エピソードのセリフの並び順）。 */
export type TimelineEntry = { scene: number; line: number; start: number; end: number };

/** feed_shorts ビューの 1 行。 */
export type FeedShort = {
  id: string;
  material_id: string;
  episode: Episode;
  audio_s3_key: string;
  timeline: TimelineEntry[];
  duration_seconds: number;
  created_at: string;
  importance: number;
  material_title: string;
  account_name: string | null;
  account_avatar_seed: string | null;
};
