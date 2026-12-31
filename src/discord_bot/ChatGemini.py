"""
# Gemini とのチャット

`GoogleTOKENControl` の OAuth 認証を使い、Gemini の Interactions API を呼び出す。

## 事前準備

| 項目 | 内容 |
|---|---|
| 有効にする API | Generative Language API |
| OAuth クライアントの種類 | デスクトップアプリ |
| テストユーザー | 自分のメールアドレスを登録する |
"""

from pathlib import Path

from google.auth.transport.requests import AuthorizedSession

from .GoogleTokenController import GoogleTOKENControl


class ChatGemini(GoogleTOKENControl):
    """
    ## Gemini チャット

    ### 定数

    | 定数 | 値 | 説明 |
    |---|---|---|
    | `API_URL` | `.../v1beta/interactions` | 送信先 |
    | `TIMEOUT` | `120` | 応答を待つ時間[秒] |

    ### 追加するメンバ(継承分は `GoogleTOKENControl` を参照)

    | メンバ | 型 | 説明 |
    |---|---|---|
    | `model` | `str` | モデル名 |
    | `system_prompt` | `str` | Gemini への初期設定 |
    | `history` | `bool` | 会話履歴を引き継ぐか |
    | `option_gemini` | `dict` | Gemini の生成設定 |
    | `last_id` | `str \\| None` | 直前の応答の ID。`None` は新しい会話 |
    """

    API_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
    TIMEOUT = 120

    def __init__(
        self,
        model           = "gemini-helium",                  # モデル
        system_prompt   = "フレンドリーに短く答えてください",  # Geminiの初期設定(リセット(self.reset())後も適用)
        history         = True,                             # Gemini 会話履歴保持
        saveToken       = True,                             # トークンをファイルに保存する
        option_gemini   = {                                 # Gemini の生成設定
            "thinking_level": "medium"
        }
    ):
        """
        ## 初期化(認証まで行う)

        | 引数 | 型 | 初期値 | 説明 |
        |---|---|---|---|
        | `model` | `str` | `"gemini-helium"` | モデル名 |
        | `system_prompt` | `str` | `"フレンドリーに短く答えてください"` | 初期設定(リセット後も適用) |
        | `history` | `bool` | `True` | 会話履歴を引き継ぐか |
        | `saveToken` | `bool` | `True` | トークンをファイルに保存するか |
        | `option_gemini` | `dict` | `{"thinking_level": "medium"}` | Gemini の生成設定(`generation_config` として送る) |

        ### `option_gemini` のキー

        | キー | 型 | 説明 |
        |---|---|---|
        | `thinking_level` | `str` | 思考の深さ。省略すると `"high"`(モデルの既定値) |
        | `max_output_tokens` | `int` | 出力トークン数の上限 |

        ### `thinking_level` の値

        | 値 | 傾向 |
        |---|---|
        | `"minimal"` | 思考が最も少なく速い |
        | `"low"` | 速さ重視 |
        | `"medium"` | 速さと精度の中間 |
        | `"high"` | 精度重視(モデルの既定値) |
        | `"xhigh"` | 最も深く考える |
        """
        base_dir = Path(__file__).resolve().parent
        super().__init__(
            option={
                "api_name": "Generative Language API",
                "scopes": [
                    "https://www.googleapis.com/auth/cloud-platform",
                    "https://www.googleapis.com/auth/generative-language.retriever",
                ],
                "credentials_file": base_dir / "credentials.json",
                "token_file": base_dir / "token_gemini.json",
            },
            saveToken=saveToken,
        )
        # `saveToken=True` で読み込めなかった場合(初回など)は未認証なので認証する
        if self.get() is None:
            self.login()

        self.model = model
        self.system_prompt = system_prompt
        self.history = history
        self.option_gemini = dict(option_gemini)
        self.reset()
        self._session = AuthorizedSession(self.get())

    def ask(self, prompt: str) -> str:
        """
        ## 質問して回答を受け取る

        | 引数 | 型 | 説明 |
        |---|---|---|
        | `prompt` | `str` | 質問。`reset` を含むと履歴を消す |

        | 戻り値の型 | 条件 | 内容 |
        |---|---|---|
        | `str` | 通常 | Gemini の回答 |
        | `str` | `reset` を含む | リセットしたことの通知 |

        | 例外 | 条件 |
        |---|---|
        | `RuntimeError` | API がエラーを返した、または回答が空 |
        """
        if prompt.count("reset") > 0:
            self.reset()
            return "会話履歴をリセットしました"

        body = {
            "model": self.model,
            "input": prompt,
            "system_instruction": self.system_prompt,  # 引き継がれないので毎回送る
            "generation_config": self.option_gemini,
            "store": self.history,                     # 履歴を使わないならサーバに残さない
        }
        if self.history and self.last_id:
            body["previous_interaction_id"] = self.last_id

        # OAuth では利用するプロジェクトの指定が必要
        headers = {}
        project_id = (self.credentials or {}).get("installed", {}).get("project_id")
        if project_id:
            headers["x-goog-user-project"] = project_id

        response = self._session.post(
            self.API_URL, json=body, headers=headers, timeout=self.TIMEOUT
        )
        if response.status_code != 200:
            raise RuntimeError(f"API エラー {response.status_code}: {response.text}")

        data = response.json()
        answer = "".join(
            content.get("text", "")
            for step in data.get("steps", [])
            if step.get("type") == "model_output"
            for content in step.get("content", [])
            if content.get("type") == "text"
        )
        if not answer:
            raise RuntimeError(f"回答がありません(status: {data.get('status')})")

        if self.history:
            self.last_id = data.get("id")
        return answer

    def reset(self):
        """
        ## 会話履歴のソフトリセット

        | 戻り値 | 説明 |
        |---|---|
        | `None` | `self.last_id` を `None` にする |
        """
        self.last_id = None


if __name__ == "__main__":
    with ChatGemini() as gemini: 
        while True:
            print(gemini.ask(input("> ")))