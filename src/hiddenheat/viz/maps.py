"""EPSG:3310 basemap exceedance maps and v003-vs-v004 native-grid overlay figure."""

from pathlib import Path
from typing import Any, Dict, Optional

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import box


def _plot_geom(ax, geom, crs: str, **kwargs) -> None:
    if geom is None or geom.is_empty:
        return
    gpd.GeoSeries([geom], crs=crs).plot(ax=ax, **kwargs)


def _build_sea_masked_gdf(sea_masked_df: Optional[pd.DataFrame], crs: str) -> Optional[gpd.GeoDataFrame]:
    """Convert sea-masked native pixel centers (lat_c/lon_c or latitude/longitude) into EPSG:3310 polygons."""
    if sea_masked_df is None or len(sea_masked_df) == 0:
        return None
    lat_col = "lat_c" if "lat_c" in sea_masked_df.columns else "latitude"
    lon_col = "lon_c" if "lon_c" in sea_masked_df.columns else "longitude"
    geoms = [
        box(float(r[lon_col]) - 0.05, float(r[lat_col]) - 0.05, float(r[lon_col]) + 0.05, float(r[lat_col]) + 0.05)
        for _, r in sea_masked_df.iterrows()
    ]
    return gpd.GeoDataFrame(sea_masked_df.copy(), geometry=geoms, crs="EPSG:4326").to_crs(crs)


# Fixed EPSG:3310 label anchor positions (tx, ty, ha, va) in open space with short leader lines to each CIMIS star
STATION_LABEL_ANCHORS_STD = {
    209: (-168800.0, -122500.0, "right",  "center"),  # open Monterey Bay ocean west of 209
    129: (-152200.0, -118400.0, "center", "bottom"),  # open gap north of N36.9_W121.7
    116: (-151000.0, -138800.0, "center", "bottom"),  # open gap north of N36.7_W121.7, east of Castroville
    214: (-134000.0, -150200.0, "center", "bottom"),  # open gap between N36.7_W121.5 and N36.6_W121.5
}
STATION_LABEL_ANCHORS_SLIDE = {
    209: (-168800.0, -124000.0, "right",  "center"),  # open Monterey Bay ocean west of 209
    129: (-155800.0, -116700.0, "center", "center"),  # open gap between N37.0_W121.8, N37.0_W121.7 & N36.9_W121.7
    116: (-151200.0, -149900.0, "center", "center"),  # open gap south of N36.7_W121.7, west of Salinas
    214: (-133800.0, -149800.0, "center", "center"),  # open gap between N36.7_W121.5 and N36.6_W121.5
}


CITY_STYLE_STD = {
    "Aptos":        (-1700, -1400, "right", "top"),
    "Watsonville":  (-2100,  1500, "right", "bottom"),
    "Moss Landing": (-1100,   200, "right", "center"),
    "Castroville":  (-1100,  -500, "right", "top"),
    "Marina":       (-1100,   200, "right", "center"),
    "Salinas":      (0,     -1300, "center", "top"),
}

CELL_LABEL_NUDGE = {
    "cell_01": (0.0,  2100.0),
    "cell_04": (0.0, -2100.0),
    "cell_12": (0.0,  2300.0),
    "N37.0_W121.9": (0.0,  2100.0),
    "N36.9_W121.8": (0.0, -2100.0),
    "N36.7_W121.6": (0.0,  2300.0),
}


def render_exceedance_basemap(
    cell_summary_df: pd.DataFrame,
    all_cells_meta: pd.DataFrame,
    dwr_gdf: gpd.GeoDataFrame,
    basemap: Dict[str, Any],
    limit_key: str,
    out_path: Path,
    slide_mode: bool = False,
    version_tag: str = "M3 v002 (Native ERA5-Land v004)",
    year: int = 2022,
    sea_masked_df: Optional[pd.DataFrame] = None,
    stations_df: Optional[pd.DataFrame] = None,
    sep14_range_txt: str = "0.2 to 2.5 °C",
    vmax_override: Optional[float] = None,
) -> None:
    """Render 2-panel EPSG:3310 exceedance map with sea-mask hatching, CIMIS stars with leader lines, and 'How to read' box."""
    crs = basemap["crs"]
    xmin, xmax, ymin, ymax = basemap["bounds"]
    dwr_3310 = dwr_gdf.to_crs(crs)
    sea_gdf = _build_sea_masked_gdf(sea_masked_df, crs)
    to_3310 = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    cell_geoms = [
        box(float(r["longitude"]) - 0.05, float(r["latitude"]) - 0.05, float(r["longitude"]) + 0.05, float(r["latitude"]) + 0.05)
        for _, r in all_cells_meta.iterrows()
    ]
    cells_gdf = gpd.GeoDataFrame(all_cells_meta.copy(), geometry=cell_geoms, crs="EPSG:4326").to_crs(crs)

    sub = cell_summary_df[cell_summary_df["limit_key"] == limit_key]
    sr_map = sub[sub["estimate"] == "station_referenced"].set_index("group_id")["season_exc_hrs"].to_dict()
    gr_map = sub[sub["estimate"] == "grid"].set_index("group_id")["season_exc_hrs"].to_dict()

    cells_gdf["val_sr"] = cells_gdf["cell_id"].map(sr_map)
    cells_gdf["val_grid"] = cells_gdf["cell_id"].map(gr_map)
    cells_gdf["has_strawberries"] = cells_gdf["strawberry_ha"] > 0

    data_vmax = float(max(cells_gdf["val_sr"].dropna().max(), cells_gdf["val_grid"].dropna().max(), 1.0))
    vmax = float(vmax_override) if vmax_override is not None else data_vmax
    norm = mcolors.Normalize(vmin=0.0, vmax=vmax)
    cmap = plt.get_cmap("YlOrRd")
    km_fmt = mticker.FuncFormatter(lambda val, pos: f"{val / 1000.0:.0f}")

    has_borrowed_col = "is_sea_masked_borrowed" in dwr_3310.columns and bool(dwr_3310["is_sea_masked_borrowed"].any())
    if has_borrowed_col:
        dwr_direct = dwr_3310[~dwr_3310["is_sea_masked_borrowed"]]
        dwr_borrowed = dwr_3310[dwr_3310["is_sea_masked_borrowed"]]
    else:
        dwr_direct = dwr_3310
        dwr_borrowed = dwr_3310.iloc[0:0]

    n_flds = len(dwr_3310)
    tot_ha = float(dwr_3310["area_ha"].sum()) if "area_ha" in dwr_3310.columns else float(all_cells_meta["strawberry_ha"].sum())
    season_lbl = f"{year} season (May–Oct {year}; DWR {year} crop map)"
    scale_note = f"Colour scale shared across years (0–{int(round(vmax))} h)" if vmax_override is not None else "Shared colour scale across panels"
    if limit_key == "rel_300":
        cbar_lbl_std = f"{year} Shift 06:00–15:00 PDT (9 hourly periods, hour-ending 07:00–15:00) · NIOSH moderate work (300 W) Exceedance Hours (WBGT ≥ 28.2 °C; shared 0–36 h)"
        cbar_lbl_slide = f"{year} NIOSH moderate work (300 W) Exceedance Hours (WBGT ≥ 28.2 °C; colour scale shared across years)"
        sup_title = (
            f"Hidden Heat — {season_lbl}: NIOSH moderate work (300 W) REL Exceedance Hours\n"
            f"{scale_note} | DWR {year} Final MAIN_CROP == T20 ({n_flds:,} fields, {tot_ha:,.0f} ha) | EPSG:3310 (km)"
        )
    else:
        cbar_lbl_std = f"{year} Shift 06:00–15:00 PDT (9 hourly periods, hour-ending 07:00–15:00) · NIOSH heavy work (415 W) Exceedance Hours (WBGT ≥ 26.6 °C)"
        cbar_lbl_slide = f"{year} Shift-Hour NIOSH heavy work (415 W) Exceedance Hours (WBGT ≥ 26.6 °C)"
        sup_title = (
            f"Hidden Heat — {season_lbl}: NIOSH heavy work (415 W) REL Exceedance Hours\n"
            f"{scale_note} | DWR {year} Final MAIN_CROP == T20 ({n_flds:,} fields, {tot_ha:,.0f} ha) | EPSG:3310 (km)"
        )

    if slide_mode:
        fig, axes = plt.subplots(1, 2, figsize=(13.33, 11.4), sharex=True, sharey=True, dpi=220)
        panel_specs = [
            ("val_sr", "Adjusted to ground stations\n(station-referenced)"),
            ("val_grid", "Raw grid — the warmer of the\ntwo estimates (uncorrected)"),
        ]
        fs_title, fs_axis, fs_tick = 15.0, 14.0, 14.0
        fs_cell, fs_nosc, fs_city = 10.5, 10.0, 14.0
        fs_bay, fs_leg, fs_sb, fs_na, fs_cbar, fs_footer = 14.5, 14.0, 14.0, 16.0, 14.0, 14.0
    else:
        fig, axes = plt.subplots(1, 2, figsize=(14.4, 10.7), sharex=True, sharey=True, dpi=220)
        panel_specs = [
            ("val_sr", "Adjusted to ground stations (station-referenced)"),
            ("val_grid", "Raw grid — the warmer of the two estimates (uncorrected)"),
        ]
        fs_title, fs_axis, fs_tick = 10.2, 9.5, 8.8
        fs_cell, fs_nosc, fs_city = 6.3, 5.8, 8.1
        fs_bay, fs_leg, fs_sb, fs_na, fs_cbar, fs_footer = 10.5, 8.0, 8.5, 12.0, 9.0, 7.6

    halo = [pe.withStroke(linewidth=3.0 if slide_mode else 2.4, foreground="white", alpha=0.92)]
    bay_halo = [pe.withStroke(linewidth=2.5, foreground="#d9e8f2", alpha=0.9)]
    places_df = basemap["places_df"]

    for idx, (ax, (col, title)) in enumerate(zip(axes, panel_specs)):
        ax.set_facecolor("#f4f3ef")
        _plot_geom(ax, basemap["ocean_clip"], crs, facecolor="#d9e8f2", edgecolor="none", zorder=1.5)
        if basemap["roads_clip"] is not None:
            basemap["roads_clip"].plot(ax=ax, color="#c2c2c2", linewidth=0.85, alpha=0.85, zorder=1.8)

        # Sea-masked native pixels (hatched light blue, drawn underneath fields & coastline)
        if sea_gdf is not None and len(sea_gdf) > 0:
            sea_gdf.plot(ax=ax, facecolor="#a6bddb", edgecolor="#3690c0", hatch="///", alpha=0.45, linewidth=0.9, zorder=1.9)

        active_g = cells_gdf[cells_gdf["has_strawberries"]]
        inactive_g = cells_gdf[~cells_gdf["has_strawberries"]]

        active_g.plot(ax=ax, column=col, cmap=cmap, norm=norm, edgecolor="none", alpha=0.65, zorder=2.0)
        if len(inactive_g) > 0:
            inactive_g.plot(ax=ax, facecolor="#c8c8c8", edgecolor="#666666", linewidth=0.6, hatch="///", alpha=0.65, zorder=2.0)

        dwr_direct.plot(ax=ax, facecolor="#1b7837", edgecolor="#0d4a1e", linewidth=0.2, alpha=0.62, zorder=3.0)
        if len(dwr_borrowed) > 0:
            dwr_borrowed.plot(ax=ax, facecolor="#0072b2", edgecolor="#003f66", linewidth=0.45, alpha=0.84, zorder=3.4)

        _plot_geom(ax, basemap["other_county_borders"], crs, color="#7a7a7a", linestyle=(0, (3, 3)), linewidth=0.85, zorder=4.0)
        _plot_geom(ax, basemap["sc_mo_border"], crs, color="#4f4f4f", linestyle="--", linewidth=1.25, zorder=4.1)
        _plot_geom(ax, basemap["coastline_geom"], crs, color="#3a3a3a", linewidth=1.2, zorder=4.5)
        cells_gdf.plot(ax=ax, facecolor="none", edgecolor="#3f3f3f", linewidth=0.95, zorder=5.0)

        for _, r in cells_gdf.iterrows():
            c = r.geometry.centroid
            lx = float(np.clip(c.x, xmin + 3200, xmax - 3200))
            ly = float(np.clip(c.y, ymin + 3200, ymax - 3200))
            raw_id = str(r["cell_id"])
            if raw_id in CELL_LABEL_NUDGE:
                ndx, ndy = CELL_LABEL_NUDGE[raw_id]
                lx += ndx
                ly += ndy
            if raw_id.startswith("cell_"):
                short_id = raw_id.replace("cell_", "C")
                slide_id = short_id
            elif "_" in raw_id:
                short_id = raw_id
                slide_id = raw_id.replace("_", "\n")
            else:
                short_id = raw_id
                slide_id = raw_id
            if r["has_strawberries"]:
                hrs = int(round(r[col]))
                ha = int(round(r["strawberry_ha"]))
                txt = f"{hrs} h" if slide_mode else f"{short_id}\n{hrs} h ({ha:,} ha)"
                txt_col = "white" if hrs >= vmax * 0.65 else "#111111"
                ax.text(
                    lx, ly, txt, ha="center", va="center",
                    fontsize=fs_cell, fontweight="bold", color=txt_col, linespacing=1.0 if slide_mode else 1.06,
                    bbox=dict(
                        boxstyle="round,pad=0.14",
                        facecolor="#111111" if txt_col == "white" else "white",
                        alpha=(0.48 if txt_col == "white" else 0.62) if slide_mode else (0.56 if txt_col == "white" else 0.80),
                        edgecolor="none",
                    ),
                    zorder=6.0,
                )
            else:
                txt = "0 ha" if slide_mode else f"{short_id}\n0 ha"
                ax.text(
                    lx, ly, txt, ha="center", va="center",
                    fontsize=fs_nosc, fontweight="bold", color="#2b2b2b", linespacing=1.0 if slide_mode else 1.05,
                    bbox=dict(
                        boxstyle="round,pad=0.12",
                        facecolor="white",
                        alpha=0.62 if slide_mode else 0.84,
                        edgecolor="#666666",
                        linewidth=0.6,
                    ),
                    zorder=6.0,
                )

        # CIMIS stations as labelled stars on the Adjusted (left) panel with short leader lines into open space
        if idx == 0 and stations_df is not None and len(stations_df) > 0:
            anchors = STATION_LABEL_ANCHORS_SLIDE if slide_mode else STATION_LABEL_ANCHORS_STD
            for _, sr in stations_df.iterrows():
                sid = int(sr["station_id"])
                sx, sy = to_3310.transform(float(sr["longitude"]), float(sr["latitude"]))
                ax.scatter([sx], [sy], s=190 if slide_mode else 135, facecolor="#cb181d", edgecolor="white", linewidth=1.0, marker="*", zorder=7.8)
                tx, ty, ha_s, va_s = anchors.get(sid, (sx + 1500.0, sy + 1500.0, "left", "bottom"))
                ax.annotate(
                    f"#{sid}" if slide_mode else f"CIMIS {sid}",
                    xy=(sx, sy),
                    xytext=(tx, ty),
                    ha=ha_s,
                    va=va_s,
                    fontsize=14.0 if slide_mode else 7.6,
                    fontweight="bold",
                    color="#99000d",
                    path_effects=halo,
                    arrowprops=dict(arrowstyle="-", color="#99000d", lw=1.2 if slide_mode else 1.0, shrinkA=1, shrinkB=5),
                    zorder=8.2,
                )

        for _, pr in places_df.iterrows():
            bname = str(pr["basename"])
            if bname not in CITY_STYLE_STD:
                continue
            px, py = float(pr["x_3310"]), float(pr["y_3310"])
            cdx, cdy, ha, va = CITY_STYLE_STD[bname]
            ax.scatter([px], [py], s=34 if slide_mode else 22, facecolor="#1f1f1f", edgecolor="white", linewidth=0.9, zorder=7.0)
            ax.text(px + cdx, py + cdy, bname, ha=ha, va=va, fontsize=fs_city, fontweight="bold", color="#2b2b2b", path_effects=halo, zorder=7.2)

        ax.text(-174500.0, -137000.0, "Monterey\nBay", ha="center", va="center", fontsize=fs_bay, fontstyle="italic", fontweight="bold", color="#4b687d", path_effects=bay_halo, zorder=7.0)

        ax.set_xlim(xmin, xmax)
        ax.set_ylim(ymin, ymax)
        ax.xaxis.set_major_formatter(km_fmt)
        ax.yaxis.set_major_formatter(km_fmt)
        ax.tick_params(axis="both", labelsize=fs_tick)
        ax.set_aspect("equal", adjustable="box")
        ax.set_title(title, fontsize=fs_title, fontweight="bold", pad=8)
        ax.set_xlabel("Easting (km, EPSG:3310)" if slide_mode else "California Albers Easting (km, EPSG:3310)", fontsize=fs_axis, fontweight="bold")
        ax.grid(True, linestyle=":", alpha=0.35, color="#777777", zorder=1.0)

        if idx == 0:
            ax.set_ylabel("Northing (km, EPSG:3310)" if slide_mode else "California Albers Northing (km, EPSG:3310)", fontsize=fs_axis, fontweight="bold")
            sb_x = xmin + 1800
            sb_y = ymin + (3600 if slide_mode else 2600)
            sb_h = 1100 if slide_mode else 950
            ax.add_patch(mpatches.FancyBboxPatch((sb_x - 1000, sb_y - (3200 if slide_mode else 2400)), 14200 if slide_mode else 12400, 5200 if slide_mode else 4100, boxstyle="round,pad=0.1", facecolor="white", edgecolor="none", alpha=0.84, zorder=7.8))
            ax.add_patch(mpatches.Rectangle((sb_x, sb_y), 5000, sb_h, facecolor="#111111", edgecolor="#111111", zorder=8.0))
            ax.add_patch(mpatches.Rectangle((sb_x + 5000, sb_y), 5000, sb_h, facecolor="white", edgecolor="#111111", zorder=8.0))
            ax.text(sb_x, sb_y - 500, "0", ha="center", va="top", fontsize=fs_sb, fontweight="bold", zorder=8.1)
            ax.text(sb_x + 5000, sb_y - 500, "5", ha="center", va="top", fontsize=fs_sb, fontweight="bold", zorder=8.1)
            ax.text(sb_x + 10000, sb_y - 500, "10 km", ha="center", va="top", fontsize=fs_sb, fontweight="bold", zorder=8.1)
        else:
            na_x, na_y = xmax - 4200, ymax - 8800
            ax.annotate("N", xy=(na_x, na_y + 5200), xytext=(na_x, na_y), ha="center", va="center", fontsize=fs_na, fontweight="bold", arrowprops=dict(facecolor="#111111", width=4.0 if slide_mode else 3.2, headwidth=11, headlength=11), zorder=8.0)

    handles = [
        mpatches.Patch(facecolor="#1b7837", edgecolor="#0d4a1e", alpha=0.72, label=f"DWR {year} fields" if slide_mode else f"DWR {year} fields (direct native pixel)"),
    ]
    if len(dwr_borrowed) > 0:
        handles.append(
            mpatches.Patch(facecolor="#0072b2", edgecolor="#003f66", alpha=0.85, label="Sea-masked fields" if slide_mode else f"Sea-masked pixel -> nearest valid ({len(dwr_borrowed)} flds, {dwr_borrowed['area_ha'].sum():.0f} ha)")
        )
    if sea_gdf is not None and len(sea_gdf) > 0:
        handles.append(
            mpatches.Patch(facecolor="#a6bddb", edgecolor="#3690c0", hatch="///", alpha=0.55, label="Sea-masked (no data)" if slide_mode else f"Sea-masked pixel (no ERA5-Land data; n = {len(sea_gdf)})")
        )
    handles.append(
        mpatches.Patch(facecolor="#c8c8c8", edgecolor="#555555", hatch="///", alpha=0.72, label="0 ha cells" if slide_mode else "Excluded cells (0 strawberry ha)")
    )
    if stations_df is not None and len(stations_df) > 0:
        handles.append(
            plt.Line2D([0], [0], color="none", marker="*", markerfacecolor="#cb181d", markeredgecolor="white", markersize=12, label="CIMIS stations" if slide_mode else "CIMIS stations (adjusted panel)")
        )
    handles.append(
        plt.Line2D([0], [0], color="#4f4f4f", linestyle="--", lw=1.3, label="County line" if slide_mode else "County boundary")
    )

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])

    how_to_read_std = (
        "How to read this map\n"
        f"• Adjusted panel: each pixel is lowered by its nearest CIMIS station's typical gap (grid minus station) for that month and hour — "
        f"e.g., {sep14_range_txt} on September afternoons in {year}. This fixes the grid's average error, not extremes.\n"
        "• Read the two panels as a range: adjusted = lower estimate, raw grid = the warmer of the two estimates.\n"
        "• Hatched blue: no weather data (mostly water); blue fields use the nearest land pixel."
    )
    how_to_read_slide = (
        f"How to read: Left = lowered by CIMIS gap ({sep14_range_txt} Sep 2 pm, {year}); right = the warmer of the two estimates.\n"
        "Hatched blue = no weather data (mostly water); blue fields use the nearest land pixel."
    )

    if slide_mode:
        fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.515, 0.240), ncol=3, fontsize=fs_leg, frameon=True, framealpha=0.95, columnspacing=1.0, handlelength=1.3)
        cbar_ax = fig.add_axes([0.16, 0.192, 0.68, 0.019])
        cbar = fig.colorbar(sm, cax=cbar_ax, orientation="horizontal")
        cbar.set_label(cbar_lbl_slide, fontsize=fs_cbar, fontweight="bold")
        cbar.ax.tick_params(labelsize=fs_tick)
        fig.text(
            0.50, 0.088, how_to_read_slide,
            ha="center", va="bottom", fontsize=14.0, color="#1a1a1a", linespacing=1.22,
            bbox=dict(boxstyle="round,pad=0.32", facecolor="#f7fbff", edgecolor="#6baed6", linewidth=1.1, alpha=0.97),
        )
        fig.text(
            0.5, 0.008,
            f"Sources (EPSG:3310): ECMWF/ERA5_LAND/HOURLY ({year}) · CA DWR {year} Final (MAIN_CROP = T20) · CA DWR CIMIS\n"
            f"ESA WorldCover v200 · US Census TIGER Counties, Places & Roads · {version_tag}",
            ha="center", va="bottom", fontsize=14.0, color="#444444", linespacing=1.16,
        )
        plt.subplots_adjust(left=0.075, right=0.985, top=0.930, bottom=0.355, wspace=0.06)
    else:
        fig.suptitle(sup_title, fontsize=10.6, fontweight="bold", y=0.985)
        fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.51, 0.930), ncol=3, fontsize=fs_leg, frameon=True, framealpha=0.95)
        cbar_ax = fig.add_axes([0.21, 0.168, 0.58, 0.018])
        cbar = fig.colorbar(sm, cax=cbar_ax, orientation="horizontal")
        cbar.set_label(cbar_lbl_std, fontsize=fs_cbar, fontweight="bold")
        cbar.ax.tick_params(labelsize=fs_tick)
        fig.text(
            0.50, 0.052, how_to_read_std,
            ha="center", va="bottom", fontsize=8.3, color="#1a1a1a", linespacing=1.32,
            bbox=dict(boxstyle="round,pad=0.45", facecolor="#f7fbff", edgecolor="#6baed6", linewidth=1.1, alpha=0.97),
        )
        fig.text(
            0.5, 0.008,
            f"Pipeline run: {version_tag} · Basemap vector sources (EPSG:3310): ESA WorldCover v200 shoreline; US Census TIGER/2018 Counties,\n"
            f"TIGERweb Places & TIGER/2016 Roads; CA DWR/Land IQ {year} Final (MAIN_CROP == T20); CA DWR CIMIS.",
            ha="center", va="bottom", fontsize=fs_footer, color="#444444", linespacing=1.28,
        )
        plt.subplots_adjust(left=0.07, right=0.98, top=0.848, bottom=0.245, wspace=0.07)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220, facecolor="white")
    plt.close(fig)


def render_grid_overlay_v003_vs_v004(
    v003_cells_df: pd.DataFrame,
    v004_cells_df: pd.DataFrame,
    dwr_v004_gdf: gpd.GeoDataFrame,
    basemap: Dict[str, Any],
    out_path: Path,
) -> None:
    """Overlay v003 shifted getRegion squares (red dashed) vs v004 native ERA5-Land squares (navy solid) with DWR fields."""
    crs = basemap["crs"]
    xmin, xmax, ymin, ymax = basemap["bounds"]
    dwr_3310 = dwr_v004_gdf.to_crs(crs)
    dwr_direct = dwr_3310[~dwr_3310["is_sea_masked_borrowed"]]
    dwr_borrowed = dwr_3310[dwr_3310["is_sea_masked_borrowed"]]

    g_v3 = gpd.GeoDataFrame(
        v003_cells_df.copy(),
        geometry=[box(float(r["longitude"]) - 0.05, float(r["latitude"]) - 0.05, float(r["longitude"]) + 0.05, float(r["latitude"]) + 0.05) for _, r in v003_cells_df.iterrows()],
        crs="EPSG:4326",
    ).to_crs(crs)
    g_v4 = gpd.GeoDataFrame(
        v004_cells_df.copy(),
        geometry=[box(float(r["longitude"]) - 0.05, float(r["latitude"]) - 0.05, float(r["longitude"]) + 0.05, float(r["latitude"]) + 0.05) for _, r in v004_cells_df.iterrows()],
        crs="EPSG:4326",
    ).to_crs(crs)

    km_fmt = mticker.FuncFormatter(lambda val, pos: f"{val / 1000.0:.0f}")
    halo = [pe.withStroke(linewidth=2.4, foreground="white", alpha=0.92)]

    fig, ax = plt.subplots(figsize=(9.5, 10.0), dpi=220)
    ax.set_facecolor("#f4f3ef")
    _plot_geom(ax, basemap["ocean_clip"], crs, facecolor="#d9e8f2", edgecolor="none", zorder=1.5)
    if basemap["roads_clip"] is not None:
        basemap["roads_clip"].plot(ax=ax, color="#c8c8c8", linewidth=0.75, alpha=0.8, zorder=1.8)

    # DWR fields (direct green, sea-masked borrowed blue)
    dwr_direct.plot(ax=ax, facecolor="#1b7837", edgecolor="#0d4a1e", linewidth=0.2, alpha=0.68, zorder=2.5)
    if len(dwr_borrowed) > 0:
        dwr_borrowed.plot(ax=ax, facecolor="#0072b2", edgecolor="#003f66", linewidth=0.45, alpha=0.88, zorder=2.8)

    # v004 native cells (navy solid + light tint) vs v003 shifted squares (crimson dashed)
    g_v4.plot(ax=ax, facecolor="#2b8cbe", edgecolor="#08306b", linewidth=1.6, alpha=0.14, zorder=3.2)
    g_v4.plot(ax=ax, facecolor="none", edgecolor="#08306b", linewidth=1.6, zorder=4.8)
    g_v3.plot(ax=ax, facecolor="none", edgecolor="#cb181d", linestyle="--", linewidth=1.5, zorder=5.0)

    # County line & coastline
    _plot_geom(ax, basemap["sc_mo_border"], crs, color="#555555", linestyle=":", linewidth=1.1, zorder=4.0)
    _plot_geom(ax, basemap["coastline_geom"], crs, color="#3a3a3a", linewidth=1.1, zorder=4.3)

    # Label native v004 centers in dark navy
    for _, r in g_v4.iterrows():
        c = r.geometry.centroid
        lx = float(np.clip(c.x, xmin + 2600, xmax - 2600))
        ly = float(np.clip(c.y, ymin + 2600, ymax - 2600))
        if str(r["cell_id"]) in CELL_LABEL_NUDGE:
            ndx, ndy = CELL_LABEL_NUDGE[str(r["cell_id"])]
            lx += ndx
            ly += ndy
        cid = str(r["cell_id"])
        lbl = cid.replace("_", "\n") if "_" in cid else f"{cid}\n({r['latitude']:.1f},{r['longitude']:.1f})"
        ax.text(lx, ly, lbl, ha="center", va="center", fontsize=6.8, fontweight="bold", color="#08306b", linespacing=1.02, path_effects=halo, zorder=6.0)

    # Towns
    for _, pr in basemap["places_df"].iterrows():
        bname = str(pr["basename"])
        if bname not in CITY_STYLE_STD:
            continue
        px, py = float(pr["x_3310"]), float(pr["y_3310"])
        cdx, cdy, ha, va = CITY_STYLE_STD[bname]
        ax.scatter([px], [py], s=22, facecolor="#1f1f1f", edgecolor="white", linewidth=0.8, zorder=7.0)
        ax.text(px + cdx, py + cdy, bname, ha=ha, va=va, fontsize=8.0, fontweight="bold", color="#222222", path_effects=halo, zorder=7.2)

    ax.text(-175000.0, -137000.0, "Monterey\nBay", ha="center", va="center", fontsize=10.5, fontstyle="italic", fontweight="bold", color="#4b687d", zorder=7.0)
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.xaxis.set_major_formatter(km_fmt)
    ax.yaxis.set_major_formatter(km_fmt)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("California Albers Easting (km, EPSG:3310)", fontsize=9.5, fontweight="bold")
    ax.set_ylabel("California Albers Northing (km, EPSG:3310)", fontsize=9.5, fontweight="bold")
    ax.grid(True, linestyle=":", alpha=0.35, color="#777777", zorder=1.0)

    handles = [
        mpatches.Patch(facecolor="#2b8cbe", edgecolor="#08306b", alpha=0.35, lw=1.6, label=f"v004 Native ERA5-Land 0.1° pixels (n = {len(g_v4)})"),
        plt.Line2D([0], [0], color="#cb181d", linestyle="--", lw=1.6, label=f"v003 Shifted getRegion(11132) squares (n = {len(g_v3)}; −0.05° S, +0.05° E)"),
        mpatches.Patch(facecolor="#1b7837", edgecolor="#0d4a1e", alpha=0.72, label=f"DWR fields in valid native pixel ({len(dwr_direct)} flds, {dwr_direct['area_ha'].sum():,.0f} ha)"),
        mpatches.Patch(facecolor="#0072b2", edgecolor="#003f66", alpha=0.85, label=f"DWR fields in sea-masked pixel -> nearest valid ({len(dwr_borrowed)} flds, {dwr_borrowed['area_ha'].sum():,.0f} ha)"),
    ]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=1, fontsize=8.4, frameon=True, framealpha=0.95)
    ax.set_title(
        "ERA5-Land Grid Alignment Fix: v003 Shifted getRegion Squares vs. v004 Native 0.1° Pixels\n"
        "Native crsTransform=[0.1, 0, -180.05, 0, -0.1, 90.05] + full study-area / field-centroid selection",
        fontsize=10.5, fontweight="bold", pad=10,
    )
    fig.text(
        0.5, 0.008,
        "Sources (EPSG:3310): ECMWF/ERA5_LAND/HOURLY · CA DWR/Land IQ 2022 Final (MAIN_CROP==T20) · ESA WorldCover v200 · US Census TIGER",
        ha="center", va="bottom", fontsize=7.6, color="#444444",
    )
    plt.tight_layout(rect=[0, 0.03, 1, 0.98])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220, facecolor="white")
    plt.close(fig)


def render_exceedance_basemap_grid_only(
    cell_summary_df: pd.DataFrame,
    all_cells_meta: pd.DataFrame,
    dwr_gdf: gpd.GeoDataFrame,
    basemap: Dict[str, Any],
    year: int,
    limit_key: str,
    out_path: Path,
    slide_mode: bool = False,
    vmax_override: Optional[float] = None,
    sea_masked_df: Optional[pd.DataFrame] = None,
) -> None:
    """Render a 1-panel EPSG:3310 grid-only exceedance map (standard or 13.33 in slide) with sea-mask hatching & 'How to read' box."""
    crs = basemap["crs"]
    xmin, xmax, ymin, ymax = basemap["bounds"]
    dwr_3310 = dwr_gdf.to_crs(crs)
    sea_gdf = _build_sea_masked_gdf(sea_masked_df, crs)

    cell_geoms = [
        box(float(r["longitude"]) - 0.05, float(r["latitude"]) - 0.05, float(r["longitude"]) + 0.05, float(r["latitude"]) + 0.05)
        for _, r in all_cells_meta.iterrows()
    ]
    cells_gdf = gpd.GeoDataFrame(all_cells_meta.copy(), geometry=cell_geoms, crs="EPSG:4326").to_crs(crs)

    sub = cell_summary_df[(cell_summary_df["limit_key"] == limit_key) & (cell_summary_df["estimate"] == "grid")]
    gr_map = sub.set_index("group_id")["season_exc_hrs"].to_dict()
    cells_gdf["val_grid"] = cells_gdf["cell_id"].map(gr_map)
    cells_gdf["has_strawberries"] = cells_gdf["strawberry_ha"] > 0

    data_max = float(cells_gdf["val_grid"].dropna().max()) if len(cells_gdf["val_grid"].dropna()) else 1.0
    vmax = float(vmax_override) if vmax_override is not None else max(1.0, data_max)
    norm = mcolors.Normalize(vmin=0.0, vmax=vmax)
    cmap = plt.get_cmap("YlOrRd")
    km_fmt = mticker.FuncFormatter(lambda val, pos: f"{val / 1000.0:.0f}")

    has_borrowed = "is_sea_masked_borrowed" in dwr_3310.columns and bool(dwr_3310["is_sea_masked_borrowed"].any())
    dwr_direct = dwr_3310[~dwr_3310["is_sea_masked_borrowed"]] if has_borrowed else dwr_3310
    dwr_borrowed = dwr_3310[dwr_3310["is_sea_masked_borrowed"]] if has_borrowed else dwr_3310.iloc[0:0]

    if limit_key == "rel_300":
        thresh_txt = "NIOSH moderate work (300 W) REL (WBGT ≥ 28.2 °C)"
    else:
        thresh_txt = "NIOSH heavy work (415 W) REL (WBGT ≥ 26.6 °C)"

    if slide_mode:
        fig, ax = plt.subplots(figsize=(13.33, 10.2), dpi=220)
        fs_title, fs_sub, fs_axis, fs_tick = 17.0, 14.0, 14.5, 14.0
        fs_cell, fs_nosc, fs_city = 10.5, 10.0, 14.0
        fs_bay, fs_leg, fs_sb, fs_na, fs_cbar, fs_footer = 14.5, 14.0, 14.0, 16.0, 14.0, 14.0
    else:
        fig, ax = plt.subplots(figsize=(12.4, 10.2), dpi=220)
        fs_title, fs_sub, fs_axis, fs_tick = 11.4, 9.0, 9.5, 8.8
        fs_cell, fs_nosc, fs_city = 6.6, 6.0, 8.3
        fs_bay, fs_leg, fs_sb, fs_na, fs_cbar, fs_footer = 10.5, 8.2, 8.5, 12.0, 9.2, 7.6

    halo = [pe.withStroke(linewidth=3.0 if slide_mode else 2.4, foreground="white", alpha=0.92)]
    bay_halo = [pe.withStroke(linewidth=2.5, foreground="#d9e8f2", alpha=0.9)]

    ax.set_facecolor("#f4f3ef")
    _plot_geom(ax, basemap["ocean_clip"], crs, facecolor="#d9e8f2", edgecolor="none", zorder=1.5)
    if basemap["roads_clip"] is not None:
        basemap["roads_clip"].plot(ax=ax, color="#c2c2c2", linewidth=0.85, alpha=0.85, zorder=1.8)

    # Sea-masked native pixels (hatched light blue, as in QA map)
    if sea_gdf is not None and len(sea_gdf) > 0:
        sea_gdf.plot(ax=ax, facecolor="#a6bddb", edgecolor="#3690c0", hatch="///", alpha=0.45, linewidth=0.9, zorder=1.9)

    # Zero-ha hatched cells & active coloured cells
    cells_zero = cells_gdf[~cells_gdf["has_strawberries"]]
    cells_act = cells_gdf[cells_gdf["has_strawberries"]]
    if len(cells_zero) > 0:
        cells_zero.plot(ax=ax, facecolor="#c8c8c8", edgecolor="#555555", hatch="///", alpha=0.68, linewidth=0.8, zorder=2.4)
    if len(cells_act) > 0:
        face_cols = [cmap(norm(v)) for v in cells_act["val_grid"]]
        cells_act.plot(ax=ax, color=face_cols, edgecolor="none", alpha=0.76, zorder=2.6)

    # Fields on top of cell fills
    dwr_direct.plot(ax=ax, facecolor="#1b7837", edgecolor="#0d4a1e", linewidth=0.22, alpha=0.76, zorder=3.3)
    if len(dwr_borrowed) > 0:
        dwr_borrowed.plot(ax=ax, facecolor="#0072b2", edgecolor="#003f66", linewidth=0.45, alpha=0.90, zorder=3.5)

    # Coastline, county border, cell outlines
    _plot_geom(ax, basemap["sc_mo_border"], crs, color="#4f4f4f", linestyle="--", linewidth=1.2, zorder=4.2)
    _plot_geom(ax, basemap["coastline_geom"], crs, color="#3a3a3a", linewidth=1.1, zorder=4.4)
    cells_gdf.plot(ax=ax, facecolor="none", edgecolor="#3f3f3f", linewidth=0.95, zorder=5.0)

    for _, r in cells_gdf.iterrows():
        c = r.geometry.centroid
        lx = float(np.clip(c.x, xmin + 3200, xmax - 3200))
        ly = float(np.clip(c.y, ymin + 3200, ymax - 3200))
        raw_id = str(r["cell_id"])
        if raw_id in CELL_LABEL_NUDGE:
            ndx, ndy = CELL_LABEL_NUDGE[raw_id]
            lx += ndx
            ly += ndy
        slide_id = raw_id.replace("_", "\n") if "_" in raw_id else raw_id
        if r["has_strawberries"]:
            hrs = int(round(r["val_grid"]))
            ha = int(round(r["strawberry_ha"]))
            txt = f"{hrs} h" if slide_mode else f"{raw_id}\n{hrs} h ({ha:,} ha)"
            txt_col = "white" if hrs >= vmax * 0.65 else "#111111"
            ax.text(
                lx, ly, txt, ha="center", va="center",
                fontsize=fs_cell, fontweight="bold", color=txt_col, linespacing=1.0 if slide_mode else 1.06,
                bbox=dict(
                    boxstyle="round,pad=0.14",
                    facecolor="#111111" if txt_col == "white" else "white",
                    alpha=(0.48 if txt_col == "white" else 0.62) if slide_mode else (0.56 if txt_col == "white" else 0.80),
                    edgecolor="none",
                ),
                zorder=6.0,
            )
        else:
            txt = "0 ha" if slide_mode else f"{raw_id}\n0 ha"
            ax.text(
                lx, ly, txt, ha="center", va="center",
                fontsize=fs_nosc, fontweight="bold", color="#2b2b2b", linespacing=1.0 if slide_mode else 1.05,
                bbox=dict(
                    boxstyle="round,pad=0.12",
                    facecolor="white",
                    alpha=0.62 if slide_mode else 0.84,
                    edgecolor="#666666",
                    linewidth=0.6,
                ),
                zorder=6.0,
            )

    for _, pr in basemap["places_df"].iterrows():
        bname = str(pr["basename"])
        if bname not in CITY_STYLE_STD:
            continue
        px, py = float(pr["x_3310"]), float(pr["y_3310"])
        cdx, cdy, ha_a, va_a = CITY_STYLE_STD[bname]
        ax.scatter([px], [py], s=34 if slide_mode else 22, facecolor="#1f1f1f", edgecolor="white", linewidth=0.9, zorder=7.0)
        ax.text(px + cdx, py + cdy, bname, ha=ha_a, va=va_a, fontsize=fs_city, fontweight="bold", color="#2b2b2b", path_effects=halo, zorder=7.2)

    ax.text(-174500.0, -137000.0, "Monterey\nBay", ha="center", va="center", fontsize=fs_bay, fontstyle="italic", fontweight="bold", color="#4b687d", path_effects=bay_halo, zorder=7.0)
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.xaxis.set_major_formatter(km_fmt)
    ax.yaxis.set_major_formatter(km_fmt)
    ax.tick_params(axis="both", labelsize=fs_tick)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("Easting (km, EPSG:3310)" if slide_mode else "California Albers Easting (km, EPSG:3310)", fontsize=fs_axis, fontweight="bold")
    ax.set_ylabel("Northing (km, EPSG:3310)" if slide_mode else "California Albers Northing (km, EPSG:3310)", fontsize=fs_axis, fontweight="bold")
    ax.grid(True, linestyle=":", alpha=0.35, color="#777777", zorder=1.0)

    # Scale bar + North arrow
    sb_x, sb_y = xmin + 1800, ymin + (3600 if slide_mode else 2600)
    sb_h = 1100 if slide_mode else 950
    ax.add_patch(mpatches.FancyBboxPatch((sb_x - 1000, sb_y - (3200 if slide_mode else 2400)), 14200 if slide_mode else 12400, 5200 if slide_mode else 4100, boxstyle="round,pad=0.1", facecolor="white", edgecolor="none", alpha=0.84, zorder=7.8))
    ax.add_patch(mpatches.Rectangle((sb_x, sb_y), 5000, sb_h, facecolor="#111111", edgecolor="#111111", zorder=8.0))
    ax.add_patch(mpatches.Rectangle((sb_x + 5000, sb_y), 5000, sb_h, facecolor="white", edgecolor="#111111", zorder=8.0))
    ax.text(sb_x, sb_y - 500, "0", ha="center", va="top", fontsize=fs_sb, fontweight="bold", zorder=8.1)
    ax.text(sb_x + 5000, sb_y - 500, "5", ha="center", va="top", fontsize=fs_sb, fontweight="bold", zorder=8.1)
    ax.text(sb_x + 10000, sb_y - 500, "10 km", ha="center", va="top", fontsize=fs_sb, fontweight="bold", zorder=8.1)

    na_x, na_y = xmax - 4200, ymax - 8800
    ax.annotate("N", xy=(na_x, na_y + 5200), xytext=(na_x, na_y), ha="center", va="center", fontsize=fs_na, fontweight="bold", arrowprops=dict(facecolor="#111111", width=4.0 if slide_mode else 3.2, headwidth=11, headlength=11), zorder=8.0)

    handles = [
        mpatches.Patch(facecolor="#1b7837", edgecolor="#0d4a1e", alpha=0.72, label=f"DWR {year} fields (direct)" if slide_mode else f"DWR {year} Final fields (direct native pixel)"),
    ]
    if len(dwr_borrowed) > 0:
        handles.append(
            mpatches.Patch(facecolor="#0072b2", edgecolor="#003f66", alpha=0.85, label="Sea-masked fields" if slide_mode else f"Sea-masked pixel -> nearest valid ({len(dwr_borrowed)} flds, {dwr_borrowed['area_ha'].sum():.0f} ha)")
        )
    if sea_gdf is not None and len(sea_gdf) > 0:
        handles.append(
            mpatches.Patch(facecolor="#a6bddb", edgecolor="#3690c0", hatch="///", alpha=0.55, label="Sea-masked (no data)" if slide_mode else f"Sea-masked pixel (no ERA5-Land data; n = {len(sea_gdf)})")
        )
    handles.extend([
        mpatches.Patch(facecolor="#c8c8c8", edgecolor="#555555", hatch="///", alpha=0.72, label="0 ha cells" if slide_mode else "Excluded cells (0 strawberry ha)"),
        plt.Line2D([0], [0], color="#4f4f4f", linestyle="--", lw=1.3, label="County line" if slide_mode else "County boundary"),
    ])

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])

    how_to_read_std = (
        "How to read this map\n\n"
        "• Each square = one ERA5-Land weather pixel\n"
        "  (~9 × 11 km). Colour = hours over the NIOSH\n"
        "  moderate work (300 W) limit (WBGT ≥ 28.2 °C),\n"
        "  06:00–15:00 PDT (9 hourly periods, hour-ending\n"
        f"  07:00–15:00), May–Oct (colour scale shared\n"
        f"  across years: 0–{int(round(vmax))} h).\n\n"
        "• Hatched blue squares: no weather data —\n"
        "  ERA5-Land treats these pixels as mostly water.\n"
        "  Blue fields there use the nearest land\n"
        "  pixel's weather.\n\n"
        "• Raw grid — not adjusted to ground stations.\n"
        "  It averaged ~1.8–1.9 °C above nearby CIMIS\n"
        "  stations (2022: +1.76 °C; 2023: +1.90 °C),\n"
        "  so these hours are likely on the warm side.\n\n"
        "• Small-acreage cells carry little weight —\n"
        "  check the ha label."
    )
    how_to_read_slide = (
        "How to read: Raw grid hours ≥ 28.2 °C (~1.8–1.9 °C above CIMIS; colour scale shared across years).\n"
        "Hatched blue = no weather data (mostly water); blue fields use the nearest land pixel."
    )

    if slide_mode:
        fig.suptitle(
            f"{year} season (May–Oct {year}; DWR {year} crop map) — {thresh_txt}\n"
            f"Raw grid — the warmer of the two estimates (uncorrected; colour scale shared across years: 0–{int(round(vmax))} h)",
            fontsize=14.0, fontweight="bold", y=0.975, linespacing=1.20,
        )
        cbar = fig.colorbar(sm, ax=ax, fraction=0.042, pad=0.03)
        cbar.set_label(f"{year} Exceedance Hours (shared 0–{int(round(vmax))} h)", fontsize=fs_cbar, fontweight="bold")
        cbar.ax.tick_params(labelsize=fs_tick)
        ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.22, 1.0), fontsize=fs_leg, frameon=True, framealpha=0.95)
        fig.text(
            0.50, 0.090, how_to_read_slide,
            ha="center", va="bottom", fontsize=14.0, color="#1a1a1a", linespacing=1.22,
            bbox=dict(boxstyle="round,pad=0.32", facecolor="#f7fbff", edgecolor="#6baed6", linewidth=1.1, alpha=0.97),
        )
        fig.text(
            0.5, 0.008,
            f"Sources (EPSG:3310): ECMWF/ERA5_LAND/HOURLY ({year}) · CA DWR {year} Final (MAIN_CROP = T20)\n"
            "ESA WorldCover v200 shoreline · US Census TIGER/2018 Counties, TIGERweb Places & TIGER/2016 Roads",
            ha="center", va="bottom", fontsize=14.0, color="#444444", linespacing=1.16,
        )
        plt.subplots_adjust(left=0.08, right=0.66, top=0.885, bottom=0.245)
    else:
        fig.suptitle(
            f"Hidden Heat — {year} season (May–Oct {year}; DWR {year} crop map): {thresh_txt}\n"
            f"Raw grid — not adjusted to ground stations (colour scale shared across years: 0–{int(round(vmax))} h)",
            fontsize=10.6, fontweight="bold", y=0.975, linespacing=1.22,
        )
        cbar_ax = fig.add_axes([0.11, 0.096, 0.56, 0.018])
        cbar = fig.colorbar(sm, cax=cbar_ax, orientation="horizontal")
        cbar.set_label(
            f"{year} Shift 06:00–15:00 PDT (9 hourly periods, hour-ending 07:00–15:00)\n"
            f"{thresh_txt} Exceedance Hours (Raw Grid; shared 0–{int(round(vmax))} h)",
            fontsize=8.0, fontweight="bold", linespacing=1.18,
        )
        cbar.ax.tick_params(labelsize=fs_tick)
        fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.665, 0.895), ncol=1, fontsize=8.1, frameon=True, framealpha=0.95)
        fig.text(
            0.668, 0.685, how_to_read_std,
            ha="left", va="top", fontsize=8.4, color="#1a1a1a", linespacing=1.32,
            bbox=dict(boxstyle="round,pad=0.55", facecolor="#f7fbff", edgecolor="#6baed6", linewidth=1.1, alpha=0.97),
        )
        fig.text(
            0.5, 0.010,
            f"Sources (EPSG:3310): ECMWF/ERA5_LAND/HOURLY ({year}, native crsTransform) · CA DWR/Land IQ {year} Final (MAIN_CROP == T20, {len(dwr_3310):,} fields, {dwr_3310['area_ha'].sum():,.0f} ha);\n"
            "ESA WorldCover v200 shoreline · US Census TIGER/2018 Counties, TIGERweb Places & TIGER/2016 Roads.",
            ha="center", va="bottom", fontsize=fs_footer, color="#444444", linespacing=1.28,
        )
        plt.subplots_adjust(left=0.07, right=0.64, top=0.895, bottom=0.160)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220, facecolor="white")
    plt.close(fig)
