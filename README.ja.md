# yanma

[English](README.md) | 日本語

yanma(Yet Another Name MAsker)は、日本語のテキストから人名などの個人情報を見つけ、記号に置き換えるツールです。

```
昨日は田中さんと渋谷で映画を見た。電話は090-0000-0000です。
昨日は[[PERSON]]さんと渋谷で映画を見た。電話は[[TEL]]です。
```

**[ブラウザで試す](https://ptaszynski.github.io/yanma/)**

<a href="https://ptaszynski.github.io/yanma/"><img src="docs/demo.png" width="640" alt="オンラインデモの画面。入力した文、置き換え後のテキスト、見つかった箇所の表"></a>

yanmaは、ニックネームや「さん」の付かない名前が多いウェブ上の文章のために作られました。普通のパソコンで動き、GPUは必要ありません。テキストがパソコンの外に送られることもありません。4コアのプロセッサで、1秒間に約200万文字を処理できます。

**置き換え後のテキストは匿名ではありません。** ブログから無作為に選んだ文によるテストでは、100件の名前のうち85件が完全に消えました。また、名前以外の情報から個人が分かることもあります。置き換え後のテキストを他の人に渡す前に、[制限事項](docs/accuracy.md#limits)(英語)をお読みください。

## 置き換えるもの

| 記号 | 対象 | 例 |
|---|---|---|
| `[[PERSON]]` | 一般の人の名前(姓、名、氏名、ニックネーム) | `まみちゃんと遊んだ` → `[[PERSON]]ちゃんと遊んだ` |
| `[[PUBLIC_PERSON]]` | 著名人の名前 | `織田信長の本` → `[[PUBLIC_PERSON]]の本` |
| `[[USER]]` | @の後ろのアカウント名 | `@taro_01` → `@[[USER]]` |
| `[[ADDRESS]]` | 郵便番号と、住所のうち市区町村より後ろの部分 | `千代田区丸の内9-9-9` → `千代田区[[ADDRESS]]` |
| `[[URL]]` | URL | `http://example.com/blog/` |
| `[[EMAIL]]` | メールアドレス | `taro@example.co.jp` |
| `[[TEL]]` | 電話番号 | `090-0000-0000` |
| `[[BANK_ACCOUNT]]` | 銀行などの口座番号 | `口座番号は1234567です` → `口座番号は[[BANK_ACCOUNT]]です` |

都市、駅、会社、学校、店、架空の人物の名前と、年齢、日付は、意図的に残しています。すべての種類と規則は[docs/rules.md](docs/rules.md)(英語)で説明しています。

## インストール

Linux、macOS、Windowsのいずれかと、Python 3.11~3.14が必要です。

```
python -m pip install yanma
```

最初に使うときに、辞書(47 MB)を自動的にダウンロードします。その後はネットワークに接続しなくても使えます。Python 3.15で使う場合や、ネットワークに接続していないパソコンで使う場合は、[docs/installation.md](docs/installation.md)(英語)をご覧ください。

## 使い方

コマンドライン:

```
yanma text "昨日は田中さんと遊んだ。"
yanma file blog.txt --out masked.txt
yanma demo
```

1行目は短いテキストを、2行目はファイルを処理します。ファイルには、1行に1文または1段落を書いてください。大きさの制限はありません。3行目は、自分のパソコンでデモのページを開きます。

Python:

```python
>>> import yanma
>>> yanma.mask("昨日は田中さんと遊んだ。")
'昨日は[[PERSON]]さんと遊んだ。'
>>> yanma.spans("昨日は田中さんと遊んだ。")
[Span(start=3, end=5, type='PERSON', reason='found')]
```

置き換える種類と記号の形は変更できます。すべてのオプションは[docs/usage.md](docs/usage.md)(英語)で説明しています。

## オンラインデモとオフラインデモ

| | [オンラインデモ](https://ptaszynski.github.io/yanma/) | オフラインデモ(`yanma demo`) |
|---|---|---|
| テキスト | 1文、1,000文字まで | 長さの制限なし。ファイルも可 |
| インストール | 不要 | 必要 |
| 処理する場所 | ブラウザの中 | 自分のパソコン |

どちらのデモも、同じページ、同じ辞書、同じ規則を使います。詳しくは[docs/demo.md](docs/demo.md)(英語)をご覧ください。

## 名前の見つけ方

まず、MeCabがテキストを単語に分けます。そのための辞書は、SudachiDictの単語、日本語版ウィキペディアの人名約57万7千件、その他の姓と名約16万4千件から作りました。次に、条件付き確率場(CRF)が、それぞれの単語が人名の一部である確率を計算します。手がかりは、単語自体、辞書での分類、文字の種類、前後2語ずつの単語です。300行以上のテキストでは、近くの行にある同じ名前も調べます。ある行では判断しにくいニックネームも、別の行でははっきり分かることが多いためです。その他の個人情報は、規則で見つけます。ニューラルネットワークは使っていません。

詳しくは[docs/method.md](docs/method.md)(英語)をご覧ください。

## 精度

日本語のブログから無作為に選んだ2,000文(人名322件)での結果です。

| プログラム | 適合率 | 再現率 | F1 | 1文字も残らなかった名前 |
|---|---|---|---|---|
| MeCabとIPADIC | 22.6% | 28.6% | 25.2% | 28.6% |
| yanma | 75.4% | 81.7% | 78.4% | 85.1% |

学習用とテスト用の文のラベルは、Anthropicの大規模言語モデルClaudeが付けました。このテストで使った辞書には、同じブログから集めた806件のニックネームも入っていました。これらは一般の人の名前なので、公開している辞書には入れていません。このテストの詳細、公開版を他の4つのコーパスで試した結果、制限事項は、[docs/accuracy.md](docs/accuracy.md)(英語)にまとめています。

## 説明書(英語)

- [インストール](docs/installation.md)
- [使い方](docs/usage.md)
- [規則](docs/rules.md)
- [方法](docs/method.md)
- [精度、速度、制限事項](docs/accuracy.md)
- [オンラインデモとオフラインデモ](docs/demo.md)
- [新しい辞書と重みの作り方](docs/training.md)
- [開発](docs/development.md)
- [データのライセンス](docs/licenses.md)
- [変更履歴](CHANGELOG.md)

## 質問と誤りの報告

誤りを見つけた場合は、[Issues](https://github.com/ptaszynski/yanma/issues)でお知らせください。内容は公開されるため、例には架空の名前を使ってください。

## 引用

研究でyanmaを使う場合は、使用したバージョンを引用してください。

> Ptaszynski, M. (2027). yanma: finding and masking personal names in Japanese text (version 1.0.1). Zenodo. https://doi.org/10.5281/zenodo.25857536

Zenodoでは、バージョンごとにDOIが付与されます。[10.5281/zenodo.25857535](https://doi.org/10.5281/zenodo.25857535)は全バージョン共通のDOIで、最新版のページにつながります。引用情報は[CITATION.cff](CITATION.cff)にもあり、GitHubの「Cite this repository」ボタンからも確認できます。

## 作者とライセンス

yanmaは、Michal PtaszynskiがClaude(Anthropic)の支援を受けて作成しました。

プログラムのライセンスは[BSD 3-Clause](LICENSE)です。辞書と人名の一覧には、日本語版ウィキペディアやSudachiDictなどのデータが含まれています。これらにはCC BY-SA 4.0と、[docs/licenses.md](docs/licenses.md)(英語)に記載したライセンスが適用されます。

「ヤンマ」は、大型のトンボの呼び名でもあります。
