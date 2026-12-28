import requests
from bs4 import BeautifulSoup


TARGET_URL = "https://www.cnki.net/"


def get_body_text(url):
    """获取指定网页 body 标签中的纯文本."""
    try:
        response = requests.get(
            url,
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0"}
        )
        response.raise_for_status()
        response.encoding = response.apparent_encoding

        soup = BeautifulSoup(response.text, "html.parser")
        body = soup.find("body")

        if body is None:
            print(f"未找到 body 标签：{url}")
            return None

        text = body.get_text(separator="\n", strip=True)

        if not text:
            print(f"body 中没有文本：{url}")
            return None

        return text

    except requests.exceptions.RequestException as e:
        print(f"请求失败：{url}，原因：{e}")
        return None


if __name__ == "__main__":
    text = get_body_text(TARGET_URL)

    if text is not None:
        for number in range(1, 4):
            output_filename = f"{number}.txt"

            with open(output_filename, "w", encoding="utf-8") as f:
                f.write(text)

            print(f"网页内容已保存到 {output_filename}")