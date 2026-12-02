# Koburi こぶり

[日本語](#日本語) · [English](#english)

![こぶりの書体見本。かなと漢字、欧文を組み合わせ、丸みと太さの違いを比較しています。](Koburi-specimen.png)

## 日本語

こぶりは、ひらがな・カタカナ・漢字に、Allo の欧文を合わせた独立したバリアブルフォントです。和文と欧文の太さをそろえて変えたり、線の端や角を少しずつ丸くしたりできます。初版の 0.1 は正体で、標準設定は太さ 400、丸み 50 です。

### 試し書きとインストール

[書体見本](specimen.html)をダウンロードしてブラウザーで開くと、好きな文章を入力して太さと丸みを試せます。見本にはフォントを埋め込んであり、オフラインでも使えます。

アプリで使うには [TrueType フォント](fonts/Koburi-Variable.ttf)をダウンロードします。Mac ではファイルを開いて Font Book でインストールし、Windows ではファイルを右クリックして「インストール」を選びます。アプリの書体一覧で **Koburi** を選んでください。丸みは、カスタム軸を調整できるアプリで変更できます。

### 収録文字

- ひらがな・カタカナの両 Unicode ブロックに割り当てられた全文字を収録しています。濁点・半濁点や、ゝ・ヽなどの繰り返し記号も含みます。
- アイヌ語の表記などに使う拡張カタカナ 16 字と、半角の約物・カタカナ・濁点類 63 字（U+FF61–U+FF9F）を収録しています。
- CJK 統合漢字は 6,421 字です。常用漢字 2,136 字と、JIS X 0208 の第 1・第 2 水準漢字 6,355 字をすべて含みます。両者には重複があります。
- 「」や読点、句点、長音符には縦組み用の字形があります。

### 字形の設計

和文は M PLUS 1 を基に、JIS 漢字 1,124 字、かな・記号 24 字、半角文字 63 字、全角の円記号を Noto Sans JP の日本語字形で補いました。丸める箇所には補間できる曲線を加え、線の太さと隣り合う線分の長さに合わせて丸みを調整しています。画が接する箇所では、その接点を保ちます。

欧文は Josh Puckett による Allo の本文用字形（光学サイズ 14）です。Allo は Rasmus Andersson による Inter を基に制作されました。

かな・半角文字・漢字など 6,691 字は、太さ 100・400・900 のそれぞれで丸みを両端に設定し、字形が描画されることを確認しました。縦組みの約物、基底文字と濁点を別々に入力した表記、和欧混植もサンプルで検証しています。全漢字の一字ずつの目視校正は今後の課題です。

## English

Koburi is an independent Japanese variable typeface that pairs hiragana, katakana and kanji with Allo’s Latin letters. Weight and roundness work across both scripts. Use weight to change the thickness of the strokes, and roundness to soften their ends and corners. Version 0.1 is upright. Its default is Regular at weight 400 and roundness 50.

### Try it and install it

Download the [type specimen](specimen.html) and open it in a browser. Enter your own text and move the sliders, or enlarge a single character to inspect its strokes. The specimen includes its webfont and works offline.

Download the [TrueType font](fonts/Koburi-Variable.ttf). On macOS, open the file and install it in Font Book. On Windows, right-click the file and choose **Install**. Select **Koburi** in your application. Apps that expose custom variation axes let you adjust roundness.

### Character coverage

- Every assigned character in the main Unicode Hiragana and Katakana blocks, including voicing and iteration marks.
- All 16 Katakana Phonetic Extensions and all 63 halfwidth punctuation, katakana and voicing characters at U+FF61–U+FF9F.
- 6,421 CJK unified ideographs, covering all 2,136 jōyō kanji and all 6,355 kanji in JIS X 0208 levels 1 and 2. The two sets overlap.
- Vertical forms for Japanese punctuation and marks, including 「」, 、, 。 and ー.

### About the drawings

Most Japanese outlines start with M PLUS 1. The Japanese designs in Noto Sans JP supply a further 1,124 JIS kanji, 24 kana and marks, 63 halfwidth characters and the fullwidth yen sign. Koburi adds compatible curves at selected corners. Their radius varies with stroke weight and the length of the neighboring edges, with tighter limits where strokes meet.

The Latin letters come from Josh Puckett’s Allo at its text optical size of 14. Allo began with Rasmus Andersson’s Inter.

Rendering checks covered 6,691 mapped kana, marks, halfwidth forms and ideographs at weights 100, 400 and 900, with roundness at both extremes. Sample checks also covered vertical punctuation, decomposed voicing marks and mixed Japanese–Latin text. Individual visual review of every kanji remains open.

## 可変軸 / Variation axes

| 設定 / Control | OpenType | 範囲 / Range | 標準 / Default |
| --- | --- | --- | --- |
| 太さ / Weight | `wght` | 100–900 | 400 |
| 丸み / Roundness | `ROND` | 0–100 | 50 |

## ウェブで使う / Web use

[WOFF2](fonts/Koburi-Variable.woff2) · CSS

```css
@font-face {
  font-family: 'Koburi';
  src: url('./fonts/Koburi-Variable.woff2') format('woff2');
  font-weight: 100 900;
  font-style: normal;
  font-display: swap;
}

.example {
  font-family: 'Koburi', sans-serif;
  font-weight: 600;
  font-variation-settings: 'ROND' 80;
}
```

## ビルド・ライセンス / Build and license

ビルドスクリプトは指定バージョンのフォントを取得し、SHA-256 で検証してから TTF と WOFF2 を生成します。こぶりのフォントは SIL Open Font License 1.1 で配布しています。

The build downloads pinned sources, verifies their SHA-256 hashes and generates TTF and WOFF2 files. Koburi is released under the SIL Open Font License 1.1.

[ビルド手順 / Build instructions](source/BUILD.md) · [著作権表示・ライセンス全文 / Copyright notices and licenses](licenses/)

[Allo](https://github.com/joshpuckett/allo) · [M PLUS](https://mplusfonts.github.io/) · [Noto Sans JP](https://github.com/notofonts/noto-cjk) · [Unicode jōyō kanji data](https://www.unicode.org/reports/tr38/#kJoyoKanji)
