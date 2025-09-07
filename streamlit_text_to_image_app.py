"""
Streamlit Prototype: Text-to-Image Story Generator
File: streamlit_text_to_image_app.py

Requirements:
- streamlit
- openai
- requests
- pillow
- fpdf

Install:
pip install streamlit openai requests pillow fpdf
"""

import os
import io
import uuid
import json
from typing import List, Dict, Any

import streamlit as st
from PIL import Image
import requests
from fpdf import FPDF
from openai import OpenAI


# -----------------------
# Utilities
# -----------------------

def init_session():
    if 'story' not in st.session_state:
        st.session_state.story = None
    if 'images' not in st.session_state:
        st.session_state.images = {}
    if 'story_id' not in st.session_state:
        st.session_state.story_id = None


def generate_story_with_openai(api_key: str, idea: str, scenes: int, genre: str, tone: str, audience: str) -> List[Dict[str, Any]]:
    """Expand idea into scenes using OpenAI and return structured JSON."""
    client = OpenAI(api_key=api_key)

    system_prompt = (
        f"You are a creative writer. Expand the following idea into {scenes} scenes. "
        "For each scene produce JSON with keys: id, title, description (1-3 short paragraphs), image_cue. "
        "Return ONLY valid JSON: a list of scene objects."
    )

    user_prompt = f"Idea: {idea}\nGenre: {genre}\nTone: {tone}\nTarget audience: {audience}\nReturn a JSON array of {scenes} scenes."

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        temperature=0.9,
    )

    text = response.choices[0].message.content

    try:
        if '```' in text:
            parts = text.split('```')
            for p in parts:
                if p.strip().startswith('['):
                    text = p
                    break
        scenes_json = json.loads(text)
    except Exception as e:
        st.error(f"Failed to parse JSON: {e}")
        st.code(text)
        return []

    for s in scenes_json:
        s.setdefault('id', str(uuid.uuid4()))
    return scenes_json


def generate_image_openai(api_key: str, prompt: str, size: str = '1024x1024') -> Image.Image:
    """Generate an image using OpenAI Images API. Returns PIL Image."""
    client = OpenAI(api_key=api_key)

    result = client.images.generate(
        model="gpt-image-1",
        prompt=prompt,
        size=size
    )

    url = result.data[0].url
    resp = requests.get(url)
    img = Image.open(io.BytesIO(resp.content))
    return img


def make_pdf(story_title: str, scenes: List[Dict[str, Any]], images: Dict[str, Image.Image]) -> bytes:
    """Create a PDF from story text and images."""
    pdf = FPDF(unit='pt', format='A4')
    pdf.set_auto_page_break(auto=True, margin=40)
    pdf.add_page()
    pdf.set_font('Helvetica', 'B', 20)
    pdf.cell(0, 30, story_title, ln=True)

    for scene in scenes:
        pdf.ln(10)
        pdf.set_font('Helvetica', 'B', 14)
        pdf.cell(0, 20, scene.get('title', 'Untitled'), ln=True)
        pdf.ln(4)
        pdf.set_font('Helvetica', '', 11)
        text = scene.get('description', '')
        pdf.multi_cell(0, 14, text)

        img = images.get(scene['id'])
        if img is not None:
            buf = io.BytesIO()
            img_rgb = img.convert('RGB')
            img_rgb.save(buf, format='JPEG')
            buf.seek(0)
            tmp_name = f"/tmp/{scene['id']}.jpg"
            with open(tmp_name, 'wb') as f:
                f.write(buf.read())
            page_width = 595
            max_w = page_width - 80
            pdf.image(tmp_name, w=max_w)
            pdf.ln(6)

    out = pdf.output(dest='S').encode('latin-1')
    return out


# -----------------------
# Streamlit App UI
# -----------------------

def main():
    st.set_page_config(page_title='Text-to-Image Story Generator', layout='wide')
    st.title('📖 Text-to-Image Story Generator')

    init_session()

    # Sidebar
    with st.sidebar.expander('⚙️ API Keys & Settings', expanded=True):
        openai_api_key = st.text_input('OpenAI API Key', type='password')
        if not openai_api_key:
            openai_api_key = os.getenv('OPENAI_API_KEY', '')

        default_model = st.selectbox('Text model', options=['gpt-4o-mini', 'gpt-4o', 'gpt-4'], index=0)
        default_image_size = st.selectbox('Image size', options=['512x512', '768x768', '1024x1024'], index=2)

    # Main input
    with st.form('input_form'):
        st.subheader('✍️ Enter your story idea')
        idea = st.text_area('Story Idea', height=80, value='A lonely robot finds a flower in a post-apocalyptic city.')
        col1, col2, col3 = st.columns(3)
        with col1:
            genre = st.selectbox('Genre', ['Sci-fi', 'Fantasy', 'Mystery', 'Comedy', 'General'], index=0)
        with col2:
            tone = st.selectbox('Tone', ['Dark', 'Lighthearted', 'Epic', 'Mysterious'], index=0)
        with col3:
            audience = st.selectbox('Audience', ['Kids', 'Teens', 'Adults'], index=1)

        scenes_count = st.slider('Number of scenes', 3, 6, 4)
        art_style = st.selectbox('Art style', ['Realistic', 'Cartoon', 'Anime', 'Watercolor', 'Oil painting'], index=3)

        submitted = st.form_submit_button('Generate Story')

    if submitted:
        if not idea.strip():
            st.warning('Please enter a story idea.')
        elif not openai_api_key:
            st.warning('Please provide an OpenAI API key.')
        else:
            with st.spinner('Generating story...'):
                scenes = generate_story_with_openai(api_key=openai_api_key, idea=idea, scenes=scenes_count, genre=genre, tone=tone, audience=audience)
                if scenes:
                    st.session_state.story = {
                        'title': idea[:60] + ('...' if len(idea) > 60 else ''),
                        'scenes': scenes,
                        'meta': {'genre': genre, 'tone': tone, 'audience': audience, 'art_style': art_style}
                    }
                    st.session_state.story_id = str(uuid.uuid4())
                    st.success('✅ Story generated! Now generate images for each scene.')
                    st.session_state.images = {}

    # Story editor
    if st.session_state.story:
        story = st.session_state.story
        st.header('📜 Story Preview')
        st.markdown(f"**Title:** {story['title']} — *{story['meta']['genre']}, {story['meta']['tone']}*")

        scenes = story['scenes']

        for idx, scene in enumerate(scenes):
            st.divider()
            cols = st.columns([2, 1])
            with cols[0]:
                st.subheader(f"Scene {idx+1}: {scene.get('title','')}")
                new_desc = st.text_area(f"description_{scene['id']}", value=scene.get('description',''), height=120)
                st.session_state.story['scenes'][idx]['description'] = new_desc
                st.text_input(f"image_cue_{scene['id']}", value=scene.get('image_cue',''), key=f"cue_{scene['id']}")

            with cols[1]:
                st.markdown('**Image Preview**')
                img_obj = st.session_state.images.get(scene['id'])
                if img_obj is not None:
                    st.image(img_obj, use_column_width=True)
                else:
                    st.info('No image yet.')

                img_prompt = scene.get('image_cue') or scene.get('title','')
                if st.button('🎨 Generate Image', key=f'gen_img_{scene["id"]}'):
                    if not openai_api_key:
                        st.warning('Provide an OpenAI API key.')
                    else:
                        composed_prompt = f"{img_prompt}. Art style: {story['meta']['art_style']}. {story['meta']['tone']} mood."
                        with st.spinner('Generating image...'):
                            try:
                                img = generate_image_openai(api_key=openai_api_key, prompt=composed_prompt, size=default_image_size)
                                st.session_state.images[scene['id']] = img
                                st.experimental_rerun()
                            except Exception as e:
                                st.error(f'Image generation failed: {e}')

        st.divider()
        if st.button('📥 Export to PDF'):
            with st.spinner('Creating PDF...'):
                pdf_bytes = make_pdf(story_title=story['title'], scenes=st.session_state.story['scenes'], images=st.session_state.images)
                st.download_button('Download PDF', data=pdf_bytes, file_name=f"{story['title']}.pdf", mime='application/pdf')


if __name__ == '__main__':
    main()
