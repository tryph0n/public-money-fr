import streamlit as st

st.set_page_config(page_title="Argent public", page_icon=None)

st.title("Argent public de la France")
st.write(
    "Trois projets de données ouvertes sur l'argent public. "
    "Chacun répond à une question. L'application est en construction : "
    "les pages des projets sont encore vides."
)

st.info(
    "Cette application est hébergée sur une offre gratuite. Après 15 minutes sans visite, "
    "elle se met en veille. Le premier chargement peut alors durer environ une minute. "
    "Patientez : la page s'affiche ensuite normalement."
)

st.header("Finances publiques")
st.write(
    "Comment se comparent ce qu'annoncent les gouvernements successifs, ce que vote le "
    "Parlement et ce que l'État dépense et encaisse ? Et avec l'état des finances de l'État "
    "à ce moment ?"
)

st.header("Sécurité")
st.write(
    "Comment les moyens que l'État donne à la sécurité se comparent-ils aux engagements "
    "qu'il a publiés ? Quelles données publiées peuvent montrer une évolution de la "
    "délinquance ou du sentiment d'insécurité, et quelles sont leurs limites ?"
)

st.header("Élection 2027")
st.write(
    "Comment les chiffres avancés par les candidats se comparent-ils aux comptes publiés "
    "de la France ?"
)

st.caption("Voir aussi la page « À propos des données ».")
