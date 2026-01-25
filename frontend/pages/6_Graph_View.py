"""
Graph View Page - Neo4j Knowledge Graph Visualization
Visualize patient's health data as an interactive network graph.
"""

import streamlit as st
import plotly.graph_objects as go
import networkx as nx
from typing import Dict, List, Any
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from frontend.utils.api_client import get_api_client
from frontend.utils.session_manager import SessionManager
from frontend.utils.styles import apply_custom_css

st.set_page_config(page_title="Graph View", page_icon="🌐", layout="wide")

# Apply Professional Styles
apply_custom_css()

# Initialize
SessionManager.init_session()
api_client = get_api_client()
patient_id = SessionManager.get_patient_id()

# Header - Clean & Professional
st.title("Knowledge Graph Visualization")
st.markdown("Interactive view of your health data relationships")
st.markdown("---")

# Get patient data
patient_data = api_client.get_patient(patient_id)
medications = api_client.get_medications(patient_id)
timeline = api_client.get_timeline(patient_id, days=30)

if not patient_data:
    st.error("Could not load patient data")
    st.stop()

# Graph type selector
graph_type = st.selectbox(
    "Select Graph View",
    [
        "Complete Health Network",
        "Medication Connections",
        "Recent Activity Timeline",
        "Conditions & Symptoms"
    ]
)

st.markdown("---")


def create_health_graph_data(patient, meds, events):
    """Create graph data structure for visualization."""
    G = nx.Graph()
    
    # Add patient node (center)
    patient_name = patient.get('name', 'Patient')
    G.add_node(patient_name, node_type='patient', color='#1f77b4', size=40)
    
    # Add medication nodes
    for med in meds:
        med_name = med.get('name', 'Unknown')
        G.add_node(med_name, node_type='medication', color='#ff7f0e', size=25)
        G.add_edge(patient_name, med_name, relationship='TAKES')
    
    # Add condition nodes
    conditions = patient.get('conditions', [])
    for cond in conditions:
        cond_name = cond.get('name', 'Unknown')
        G.add_node(cond_name, node_type='condition', color='#d62728', size=25)
        G.add_edge(patient_name, cond_name, relationship='HAS_CONDITION')
    
    # Add recent symptom nodes (last 10)
    symptoms = [e for e in events if e.get('type') == 'symptom'][:10]
    for symptom in symptoms:
        data = symptom.get('data', {})
        symp_name = data.get('name', 'Unknown')
        severity = data.get('severity', 'unknown')
        
        # Color by severity
        color_map = {
            'mild': '#2ca02c',
            'moderate': '#ffbb00',
            'severe': '#ff7700',
            'critical': '#cc0000'
        }
        color = color_map.get(severity.lower(), '#999999')
        
        node_id = f"{symp_name}_{severity}"
        G.add_node(node_id, node_type='symptom', color=color, size=20, label=symp_name)
        G.add_edge(patient_name, node_id, relationship='EXPERIENCED')
    
    return G


def plot_network_graph(G, title):
    """Create interactive plotly network graph."""
    # Get position layout
    pos = nx.spring_layout(G, k=1.5, iterations=50)
    
    # Create edges
    edge_trace = go.Scatter(
        x=[],
        y=[],
        line=dict(width=0.5, color='#888'),
        hoverinfo='none',
        mode='lines'
    )
    
    for edge in G.edges():
        x0, y0 = pos[edge[0]]
        x1, y1 = pos[edge[1]]
        edge_trace['x'] += tuple([x0, x1, None])
        edge_trace['y'] += tuple([y0, y1, None])
    
    # Create nodes
    node_trace = go.Scatter(
        x=[],
        y=[],
        text=[],
        mode='markers+text',
        hoverinfo='text',
        marker=dict(
            showscale=False,
            color=[],
            size=[],
            line=dict(width=2, color='white')
        ),
        textposition="top center",
        textfont=dict(size=10)
    )
    
    for node in G.nodes():
        x, y = pos[node]
        node_trace['x'] += tuple([x])
        node_trace['y'] += tuple([y])
        
        # Get node attributes
        node_data = G.nodes[node]
        label = node_data.get('label', node)
        node_type = node_data.get('node_type', 'unknown')
        
        # Set text label (shorter for display)
        if len(label) > 15:
            display_label = label[:12] + "..."
        else:
            display_label = label
        
        node_trace['text'] += tuple([display_label])
        node_trace['marker']['color'] += tuple([node_data.get('color', '#999')])
        node_trace['marker']['size'] += tuple([node_data.get('size', 20)])
    
    # Create figure
    fig = go.Figure(data=[edge_trace, node_trace],
                    layout=go.Layout(
                        title=title,
                        titlefont_size=16,
                        showlegend=False,
                        hovermode='closest',
                        margin=dict(b=20, l=5, r=5, t=40),
                        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                        height=600
                    ))
    
    return fig


# Display selected graph
if graph_type == "Complete Health Network":
    st.subheader("Complete Health Network")
    st.caption("Shows all connections: Patient → Medications, Conditions, Symptoms")
    
    G = create_health_graph_data(patient_data, medications, timeline)
    
    if len(G.nodes()) > 1:
        fig = plot_network_graph(G, "Your Health Knowledge Graph")
        st.plotly_chart(fig, use_container_width=True)
        
        # Stats
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Nodes", len(G.nodes()))
        with col2:
            st.metric("Total Connections", len(G.edges()))
        with col3:
            st.metric("Medication Links", len(medications))
    else:
        st.info("Not enough data to visualize. Add medications, conditions, or log symptoms!")

elif graph_type == "Medication Connections":
    st.subheader("Medication Network")
    st.caption("Medications and their side effects")
    
    G = nx.Graph()
    patient_name = patient_data.get('name', 'Patient')
    G.add_node(patient_name, node_type='patient', color='#1f77b4', size=40)
    
    for med in medications:
        med_name = med.get('name', 'Unknown')
        G.add_node(med_name, node_type='medication', color='#ff7f0e', size=30)
        G.add_edge(patient_name, med_name, relationship='TAKES')
        
        # Add side effects
        side_effects = api_client.get_side_effects(med_name)
        for se in side_effects[:5]:  # Limit to 5
            G.add_node(se, node_type='side_effect', color='#e377c2', size=15)
            G.add_edge(med_name, se, relationship='MAY_CAUSE')
    
    if len(G.nodes()) > 1:
        fig = plot_network_graph(G, "Medication & Side Effects Network")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No medications to visualize")

elif graph_type == "Recent Activity Timeline":
    st.subheader("Activity Timeline Graph")
    st.caption("Recent symptoms and events (last 30 days)")
    
    G = nx.DiGraph()  # Directed graph for timeline
    patient_name = patient_data.get('name', 'Patient')
    G.add_node(patient_name, node_type='patient', color='#1f77b4', size=40)
    
    for item in timeline[:15]:
        event_type = item.get('type', 'unknown')
        data = item.get('data', {})
        
        if event_type == 'symptom':
            name = data.get('name', 'Unknown')
            severity = data.get('severity', 'unknown')
            node_id = f"{name}_{id(item)}"
            
            color_map = {
                'mild': '#2ca02c',
                'moderate': '#ffbb00',
                'severe': '#ff7700',
                'critical': '#cc0000'
            }
            color = color_map.get(severity.lower(), '#999999')
            
            G.add_node(node_id, node_type='symptom', color=color, size=20, label=name)
            G.add_edge(patient_name, node_id, relationship='EXPERIENCED')
        
        elif event_type == 'event':
            desc = data.get('description', 'Event')
            node_id = f"event_{id(item)}"
            G.add_node(node_id, node_type='event', color='#17becf', size=18, label=desc[:20])
            G.add_edge(patient_name, node_id, relationship='HAD_EVENT')
    
    if len(G.nodes()) > 1:
        fig = plot_network_graph(G, "Recent Activity Network")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No recent activity to visualize")

else:  # Conditions & Symptoms
    st.subheader("Conditions & Related Symptoms")
    st.caption("Medical conditions and associated symptoms")
    
    G = nx.Graph()
    patient_name = patient_data.get('name', 'Patient')
    G.add_node(patient_name, node_type='patient', color='#1f77b4', size=40)
    
    # Add conditions
    conditions = patient_data.get('conditions', [])
    for cond in conditions:
        cond_name = cond.get('name', 'Unknown')
        G.add_node(cond_name, node_type='condition', color='#d62728', size=30)
        G.add_edge(patient_name, cond_name, relationship='HAS_CONDITION')
    
    # Add symptoms
    symptoms = [e for e in timeline if e.get('type') == 'symptom'][:15]
    for symptom in symptoms:
        data = symptom.get('data', {})
        name = data.get('name', 'Unknown')
        severity = data.get('severity', 'moderate')
        
        color_map = {
            'mild': '#2ca02c',
            'moderate': '#ffbb00',
            'severe': '#ff7700',
            'critical': '#cc0000'
        }
        color = color_map.get(severity.lower(), '#999999')
        
        node_id = f"{name}_{id(symptom)}"
        G.add_node(node_id, node_type='symptom', color=color, size=20, label=name)
        G.add_edge(patient_name, node_id, relationship='EXPERIENCED')
    
    if len(G.nodes()) > 1:
        fig = plot_network_graph(G, "Conditions & Symptoms Network")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No conditions or symptoms to visualize")

# Legend
st.markdown("---")
st.subheader("Legend")

col1, col2, col3, col4, col5 = st.columns(5)

with col1:
    st.markdown("🔵 **Patient**")
with col2:
    st.markdown("🟠 **Medication**")
with col3:
    st.markdown("🔴 **Condition**")
with col4:
    st.markdown("🟢 **Symptom (Mild)**")
with col5:
    st.markdown("🟡 **Symptom (Moderate)**")

# Footer
st.markdown("---")
st.caption("Interactive graph - hover over nodes for details | Data from Neo4j knowledge graph")
