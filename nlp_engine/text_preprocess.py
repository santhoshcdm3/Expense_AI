import nltk
import re
from nltk.tokenize import word_tokenize
from nltk.corpus import stopwords


for pkg in ["stopwords", "punkt", "punkt_tab"]:
    nltk.download(pkg, quiet=True)

stop_words = set(stopwords.words("english"))


def remove_spl_char(prompt: str) -> str:
    # replace every non-alphanumeric char with a space, then collapse spaces
    rsc = re.sub(r'[^a-zA-Z0-9]', " ", prompt)
    return rsc


def preprocess_text(text: str):
    return word_tokenize(text.lower())



def process_nlp(prompt):
    prompt_clean = remove_spl_char(prompt)
    if prompt_clean.strip():                       # ← check the clean string
       tokens = preprocess_text(prompt_clean)     # ← actually tokenize!
       filtered_words = [words for words in tokens if words.isalnum() and words not in stop_words ]
       filtered_words = " ".join(filtered_words)
       print("FILTERED WORDS:", filtered_words)
       return filtered_words
    else:
        print("please provide text..!")    
        return None