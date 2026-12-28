from __future__ import annotations

import argparse
import logging
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Iterable

import jieba

jieba.setLogLevel(logging.WARNING)


TOP_N = 20
TAG_PATTERN = re.compile(r"<[^>]*>")
WORD_PATTERN = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]+")


def remove_html_tags(text: str) -> str:
	"""使用正则表达式移除 HTML 标签。"""
	return TAG_PATTERN.sub(" ", text)


def remove_punctuation(text: str) -> str:
	"""使用正则表达式移除 Unicode 标点符号。"""
	punctuation = "".join(
		character
		for character in set(text)
		if unicodedata.category(character).startswith("P")
	)
	if not punctuation:
		return text
	return re.sub(f"[{re.escape(punctuation)}]", " ", text)


def tokenize(text: str) -> Iterable[str]:
	for token in jieba.cut(text):
		token = token.strip().lower()
		if token and WORD_PATTERN.search(token):
			yield token


def get_top_words(file_path: Path, limit: int = TOP_N) -> list[tuple[str, int]]:
	text = file_path.read_text(encoding="utf-8", errors="replace")
	text = remove_html_tags(text)
	text = remove_punctuation(text)
	return Counter(tokenize(text)).most_common(limit)


def get_tokens(file_path: Path) -> list[str]:
	"""读取并清洗文件，返回分词结果。"""
	text = file_path.read_text(encoding="utf-8", errors="replace")
	text = remove_html_tags(text)
	text = remove_punctuation(text)
	return list(tokenize(text))


def main() -> None:
	parser = argparse.ArgumentParser(
		description="移除文本中的 HTML 标签和标点，使用 jieba 分词并统计高频词。"
	)
	parser.add_argument(
		"file",
		nargs="?",
		type=Path,
		default=Path(__file__).with_name("2.txt"),
		help="输入文本文件（默认读取脚本同目录下的 1.txt）",
	)
	args = parser.parse_args()

	if not args.file.is_file():
		parser.error(f"找不到输入文件：{args.file}")

	print(f"文件：{args.file}")
	print(f"词频最高的 {TOP_N} 个词：")
	tokens = get_tokens(args.file)
	results = Counter(tokens).most_common(TOP_N)
	tokens_path = args.file.with_name(f"{args.file.stem}_分词结果.txt")
	top_words_path = args.file.with_name(f"{args.file.stem}_高频词.txt")
	tokens_path.write_text("\n".join(tokens), encoding="utf-8")
	top_words_path.write_text(
		"".join(
			f"{rank:2}. {word}\t{count}\n"
			for rank, (word, count) in enumerate(results, start=1)
		),
		encoding="utf-8",
	)
	print(f"分词结果已保存到：{tokens_path}")
	print(f"高频词统计已保存到：{top_words_path}")

	if not results:
		print("没有找到可统计的词。")
		return

	for rank, (word, count) in enumerate(results, start=1):
		print(f"{rank:2}. {word}\t{count}")


if __name__ == "__main__":
	main()
