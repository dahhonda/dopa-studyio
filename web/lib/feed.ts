import type { FeedPost, Reaction } from "./types";

/**
 * v1 のフィードの並べ方（ルールベース。docs/design.md の「フィード」）
 *
 * 1. 未読の投稿を優先する
 * 2. いいね・ブックマークした資料やトピックの比重を上げ、「興味なし」にした方を下げる
 * 3. 複数の資料の投稿を交互に混ぜる
 * 4. 数日前にいいねした投稿を、復習枠として約 10% 混ぜる
 */

export const REVIEW_EVERY = 10;
export const REVIEW_AFTER_MS = 2 * 24 * 60 * 60 * 1000;

const REACTION_WEIGHT = { like: 1, bookmark: 1, not_interested: -2 } as const;

type Random = () => number;

/** テストで再現できるように、種から作る乱数。 */
export function seededRandom(seed: number): Random {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function preferenceScores(posts: Map<string, FeedPost>, reactions: Reaction[]) {
  const material = new Map<string, number>();
  const topic = new Map<string, number>();
  for (const r of reactions) {
    const post = posts.get(r.post_id);
    if (!post) continue;
    const w = REACTION_WEIGHT[r.kind];
    material.set(post.material_id, (material.get(post.material_id) ?? 0) + w);
    for (const t of post.topics) topic.set(t, (topic.get(t) ?? 0) + w);
  }
  return { material, topic };
}

/** 好みに応じた重みを付けたランダムな並び（重みが大きいほど前に来やすい）。 */
function weightedShuffle(posts: FeedPost[], weight: (p: FeedPost) => number, random: Random): FeedPost[] {
  return posts
    .map((p) => ({ p, key: Math.pow(random(), 1 / weight(p)) }))
    .sort((a, b) => b.key - a.key)
    .map(({ p }) => p);
}

/** 同じ資料の投稿が続かないように並べ替える（順番はなるべく保つ）。 */
export function interleaveByMaterial(posts: FeedPost[]): FeedPost[] {
  const rest = [...posts];
  const result: FeedPost[] = [];
  while (rest.length > 0) {
    const last = result.at(-1)?.material_id;
    const index = rest.findIndex((p) => p.material_id !== last);
    result.push(...rest.splice(index === -1 ? 0 : index, 1));
  }
  return result;
}

export function rankFeed(
  posts: FeedPost[],
  reactions: Reaction[],
  seenPostIds: Set<string>,
  now: number,
  random: Random = Math.random,
): FeedPost[] {
  const byId = new Map(posts.map((p) => [p.id, p]));
  const notInterested = new Set(reactions.filter((r) => r.kind === "not_interested").map((r) => r.post_id));
  const { material, topic } = preferenceScores(byId, reactions);

  const weight = (p: FeedPost) => {
    const topicScore = p.topics.reduce((sum, t) => sum + (topic.get(t) ?? 0), 0);
    const w = 1 + 0.3 * (material.get(p.material_id) ?? 0) + 0.2 * topicScore + 0.1 * p.importance;
    return Math.max(w, 0.1);
  };

  const candidates = posts.filter((p) => !notInterested.has(p.id));
  const unseen = interleaveByMaterial(weightedShuffle(candidates.filter((p) => !seenPostIds.has(p.id)), weight, random));
  const seen = interleaveByMaterial(weightedShuffle(candidates.filter((p) => seenPostIds.has(p.id)), weight, random));

  const liked = new Set(
    reactions
      .filter((r) => (r.kind === "like" || r.kind === "bookmark") && now - Date.parse(r.created_at) >= REVIEW_AFTER_MS)
      .map((r) => r.post_id),
  );
  // 復習枠は既読の投稿だけ（同じ投稿が 2 回出ないように、未読・既読の列からは除く）
  const review = weightedShuffle(
    candidates.filter((p) => liked.has(p.id) && seenPostIds.has(p.id)),
    () => 1,
    random,
  );
  const reviewIds = new Set(review.map((p) => p.id));

  // 未読 → 既読の順に並べ、REVIEW_EVERY 件ごとに 1 件、復習枠を差し込む
  const main = [...unseen, ...seen.filter((p) => !reviewIds.has(p.id))];
  const result: FeedPost[] = [];
  for (const post of main) {
    if (review.length > 0 && result.length % REVIEW_EVERY === REVIEW_EVERY - 1) {
      result.push(review.shift()!);
    }
    result.push(post);
  }
  return [...result, ...review];
}
