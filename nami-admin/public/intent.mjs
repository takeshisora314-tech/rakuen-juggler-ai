export function classify(text) {
  const query = text.normalize('NFKC').trim();
  if (/ロジック|コード|ソース|アルゴリズム|方式.{0,12}(変|直)|採点.{0,12}(変|直)/u.test(query)) return 'review';
  if (/しないで|しなくて|するな|不要|やめて|見るだけ|確認だけ|起動せず|実行せず|せずに|再取得なし/u.test(query)) return 'status';
  if (/再取得|再実行|復旧して|直して|取り直して|答え合わせ.{0,12}(して|やって)/u.test(query)) return 'recover';
  return 'status';
}
