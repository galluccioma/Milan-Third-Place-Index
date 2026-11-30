import streamlit as st


def render_footer() -> None:
    st.divider()
    st.caption(
        "Methodological reference: [Third Place Index](https://thirdplaceindex.org/) "
        "and its [methodology](https://thirdplaceindex.org/methodology/). "
        "© Antonio Galluccio Mezio — application design and development. "
        "Place data © OpenStreetMap contributors (ODbL)."
    )
