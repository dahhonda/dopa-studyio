import "server-only";
import { GetObjectCommand, PutObjectCommand, S3Client, paginateListObjectsV2 } from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";

// BUCKET_NAME と BUCKET_REGION は Amplify の s3 統合が渡す（サーバー側だけで読める）。
// ローカル開発ではバケットをつながないので、bucketName() が null を返す

let client: S3Client | undefined;

export function bucketName(): string | null {
  return process.env.BUCKET_NAME || null;
}

function s3(): S3Client {
  client ??= new S3Client({ region: process.env.BUCKET_REGION });
  return client;
}

export function signedPutUrl(key: string, contentType: string, expiresIn = 600): Promise<string> {
  return getSignedUrl(s3(), new PutObjectCommand({ Bucket: bucketName()!, Key: key, ContentType: contentType }), {
    expiresIn,
  });
}

export function signedGetUrl(key: string, expiresIn = 3600): Promise<string> {
  return getSignedUrl(s3(), new GetObjectCommand({ Bucket: bucketName()!, Key: key }), { expiresIn });
}

export async function listKeys(prefix: string): Promise<string[]> {
  const keys: string[] = [];
  for await (const page of paginateListObjectsV2({ client: s3() }, { Bucket: bucketName()!, Prefix: prefix })) {
    keys.push(...(page.Contents ?? []).flatMap((o) => (o.Key ? [o.Key] : [])));
  }
  return keys;
}
