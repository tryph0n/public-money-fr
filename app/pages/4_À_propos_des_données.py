import streamlit as st

st.set_page_config(page_title="À propos des données", page_icon=None)

st.title("À propos des données")
st.write(
    "Les données viennent de sources publiques, en accès libre. "
    "Chaque page indiquera ses sources et sa méthode, avec un téléchargement des données "
    "affichées."
)
st.write(
    "Les tables publiées sont dans le jeu de données `sam-bot/public-money-core` sur "
    "Hugging Face. La liste des fichiers montre ce qu'il contient à ce jour."
)
st.link_button(
    "Liste des fichiers du jeu de données",
    "https://huggingface.co/datasets/sam-bot/public-money-core/tree/main",
)
