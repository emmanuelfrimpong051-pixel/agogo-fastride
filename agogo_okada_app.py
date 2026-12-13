import urllib.parse
import folium
import geopandas as gpd
from shapely.geometry import Point
import streamlit as st
from streamlit_folium import st_folium

# 1. Page Config
st.set_page_config(page_title="Agogo Okada & Dispatch", page_icon="🏍️", layout="centered")
st.title("🏍️ Agogo FastRide & Errand Dispatch")
st.caption("Okada goes everywhere: Pick any landmark, school, washing base, or tap the map!")


# 2. Load Live Spatial Layers from GeoPackage
@st.cache_data
def load_agogo_data():
    landmarks = gpd.read_file("agogo_data.gpkg", layer="landmarks")
    riders = gpd.read_file("agogo_data.gpkg", layer="riders")
    return landmarks, riders


landmarks, riders = load_agogo_data()

if "custom_pickup" not in st.session_state:
    st.session_state.custom_pickup = None
if "custom_dropoff" not in st.session_state:
    st.session_state.custom_dropoff = None
if "active_trip" not in st.session_state:
    st.session_state.active_trip = None

# 3. View Mode Switch (Passenger vs. Okada Rider)
view_mode = st.radio(
    "Select View Mode:",
    ["🙋 Passenger Booking", "🏍️ Okada Rider View"],
    horizontal=True,
)

if view_mode == "🙋 Passenger Booking":
    st.subheader("1. Set Pickup & Drop-off")
    col1, col2 = st.columns(2)

    with col1:
        pickup_mode = st.radio("Pickup Mode", ["Named Place", "Custom Map Pin"], horizontal=True)
        if pickup_mode == "Named Place":
            pickup_name = st.selectbox("📍 Pickup Location", landmarks["name"].tolist(), index=0)
            p_geom = landmarks[landmarks["name"] == pickup_name].iloc[0].geometry
            pickup_lat, pickup_lon = p_geom.y, p_geom.x
        else:
            if st.session_state.custom_pickup:
                pickup_lat, pickup_lon = st.session_state.custom_pickup
                pickup_name = f"Custom Pin ({pickup_lat:.5f}, {pickup_lon:.5f})"
                st.success(f"📍 {pickup_name}")
            else:
                p_geom = landmarks.iloc[0].geometry
                pickup_lat, pickup_lon = p_geom.y, p_geom.x
                pickup_name = "Tap map below to set Pickup"
                st.warning("Tap anywhere on the map below")

    with col2:
        dropoff_mode = st.radio("Drop-off Mode", ["Named Place", "Custom Map Pin"], horizontal=True)
        if dropoff_mode == "Named Place":
            dropoff_name = st.selectbox("🏁 Drop-off Location", landmarks["name"].tolist(), index=3)
            d_geom = landmarks[landmarks["name"] == dropoff_name].iloc[0].geometry
            dropoff_lat, dropoff_lon = d_geom.y, d_geom.x
        else:
            if st.session_state.custom_dropoff:
                dropoff_lat, dropoff_lon = st.session_state.custom_dropoff
                dropoff_name = f"Custom Pin ({dropoff_lat:.5f}, {dropoff_lon:.5f})"
                st.success(f"🏁 {dropoff_name}")
            else:
                d_geom = landmarks.iloc[3].geometry
                dropoff_lat, dropoff_lon = d_geom.y, d_geom.x
                dropoff_name = "Tap map below to set Drop-off"
                st.warning("Tap anywhere on the map below")

    # 4. Interactive Map (Tap Anywhere to Set Pickup or Drop-off)
    tap_target = st.radio(
        "👆 When you tap the map below, set that exact spot as:",
        ["📍 Custom Pickup Spot", "🏁 Custom Drop-off Spot"],
        horizontal=True,
    )

    m = folium.Map(location=[pickup_lat, pickup_lon], zoom_start=15)

    folium.Marker(
        [pickup_lat, pickup_lon],
        popup=f"Pickup: {pickup_name}",
        icon=folium.Icon(color="green", icon="play"),
    ).add_to(m)

    folium.Marker(
        [dropoff_lat, dropoff_lon],
        popup=f"Drop-off: {dropoff_name}",
        icon=folium.Icon(color="red", icon="stop"),
    ).add_to(m)

    folium.PolyLine(
        [[pickup_lat, pickup_lon], [dropoff_lat, dropoff_lon]],
        color="blue",
        weight=4,
        dash_array="5, 5",
    ).add_to(m)

    available_riders = riders[riders["status"] == "Available"].copy()
    for _, r in available_riders.iterrows():
        folium.Marker(
            [r.geometry.y, r.geometry.x],
            popup=f"🏍️ {r['rider_name']} ({r['bike_plate']})",
            icon=folium.Icon(color="orange", icon="bicycle", prefix="fa"),
        ).add_to(m)

    map_output = st_folium(m, width=700, height=400, key="agogo_dispatch_map")

    if map_output and map_output.get("last_clicked"):
        clicked_lat = map_output["last_clicked"]["lat"]
        clicked_lon = map_output["last_clicked"]["lng"]
        if "Pickup" in tap_target:
            if st.session_state.custom_pickup != (clicked_lat, clicked_lon):
                st.session_state.custom_pickup = (clicked_lat, clicked_lon)
                st.rerun()
        else:
            if st.session_state.custom_dropoff != (clicked_lat, clicked_lon):
                st.session_state.custom_dropoff = (clicked_lat, clicked_lon)
                st.rerun()

    # 5. Metric Distance (UTM Zone 30N / EPSG:32630) & Fare Calculation
    pickup_utm = gpd.GeoSeries([Point(pickup_lon, pickup_lat)], crs="EPSG:4326").to_crs(epsg=32630).iloc[0]
    dropoff_utm = gpd.GeoSeries([Point(dropoff_lon, dropoff_lat)], crs="EPSG:4326").to_crs(epsg=32630).iloc[0]

    straight_dist_m = pickup_utm.distance(dropoff_utm)
    est_road_km = (straight_dist_m * 1.3) / 1000.0
    fare_ghs = max(5.0, round(5.0 + (est_road_km * 3.0), 1))

    riders_utm = available_riders.to_crs(epsg=32630)
    available_riders["dist_to_pickup_m"] = riders_utm.geometry.distance(pickup_utm)
    nearest_rider = available_riders.sort_values("dist_to_pickup_m").iloc[0]

    st.subheader("2. Trip Estimate & Nearest Okada")
    m1, m2, m3 = st.columns(3)
    m1.metric("Est. Distance", f"{est_road_km:.2f} km")
    m2.metric("Trip Fare", f"GHS {fare_ghs:.2f}")
    m3.metric("Nearest Rider", f"{nearest_rider['dist_to_pickup_m']:.0f} m away")

    st.success(f"**Matched Rider:** {nearest_rider['rider_name']} | Plate: **{nearest_rider['bike_plate']}**")

    # 6. Safe URL Construction Using urllib.parse (Guaranteed Valid Slashes & Encoding)
    gmaps_params = urllib.parse.urlencode({
        "api": "1",
        "origin": f"{pickup_lat},{pickup_lon}",
        "destination": f"{dropoff_lat},{dropoff_lon}",
        "travelmode": "two-wheeler",
    })
    gmaps_route_url = urllib.parse.urlunparse(
        ("https", "https://google.com", "/maps/dir/", "", gmaps_params, "")
    )

    wa_message = (
        f"🏍️ *NEW AGOGO FASTRIDE BOOKING*\n"
        f"📍 *Pickup:* {pickup_name}\n"
        f"🏁 *Drop-off:* {dropoff_name}\n"
        f"💰 *Agreed Fare:* GHS {fare_ghs:.2f}\n"
        f"🗺️ *Open Route:* {gmaps_route_url}"
    )
    wa_params = urllib.parse.urlencode({"text": wa_message})
    whatsapp_url = urllib.parse.urlunparse(
        ("https", "wa.me", f"/{nearest_rider['phone']}", "", wa_params, "")
    )

    if st.button("✅ Confirm Okada Booking", type="primary", use_container_width=True):
        st.session_state.active_trip = {
            "pickup_name": pickup_name,
            "dropoff_name": dropoff_name,
            "pickup_coords": (pickup_lat, pickup_lon),
            "dropoff_coords": (dropoff_lat, dropoff_lon),
            "fare": fare_ghs,
            "distance": est_road_km,
            "rider_name": nearest_rider["rider_name"],
            "bike_plate": nearest_rider["bike_plate"],
            "gmaps_url": gmaps_route_url,
            "whatsapp_url": whatsapp_url,
        }
        st.balloons()

    if st.session_state.active_trip:
        trip = st.session_state.active_trip
        st.info(f"Booking Confirmed! **{trip['rider_name']}** is assigned to your trip.")
        b1, b2 = st.columns(2)
        with b1:
            st.link_button("📲 Send Trip to Rider on WhatsApp", trip["whatsapp_url"], use_container_width=True)
        with b2:
            st.link_button("🗺️ Open Turn-by-Turn Route (Google Maps)", trip["gmaps_url"], use_container_width=True)

else:
    # 7. Okada Rider Active Trip View
    st.subheader("🏍️ Okada Rider Live Dispatch Dashboard")
    trip = st.session_state.active_trip
    if trip:
        st.success(f"**Active Ride Assigned to:** {trip['rider_name']} ({trip['bike_plate']})")
        st.write(f"📍 **Pickup:** {trip['pickup_name']}")
        st.write(f"🏁 **Drop-off:** {trip['dropoff_name']}")
        st.write(f"💰 **Collect Fare:** GHS {trip['fare']:.2f} ({trip['distance']:.2f} km)")
        st.link_button("🗺️ Start Turn-by-Turn Navigation in Google Maps", trip["gmaps_url"], use_container_width=True)

        rider_map = folium.Map(location=trip["pickup_coords"], zoom_start=15)
        folium.Marker(trip["pickup_coords"], popup="Pickup", icon=folium.Icon(color="green")).add_to(rider_map)
        folium.Marker(trip["dropoff_coords"], popup="Drop-off", icon=folium.Icon(color="red")).add_to(rider_map)
        folium.PolyLine([trip["pickup_coords"], trip["dropoff_coords"]], color="blue", weight=4).add_to(rider_map)
        st_folium(rider_map, width=700, height=380, key="rider_live_map")

        if st.button("🏁 Complete Trip", use_container_width=True):
            st.session_state.active_trip = None
            st.rerun()
    else:
        st.info("No active ride right now. Switch to 'Passenger Booking' to confirm a trip first!")
