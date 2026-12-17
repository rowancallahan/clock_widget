"""Re-fetch the CC0 Poly Haven props/materials chosen in MODELS.md into cache/ (git-ignored). Stdlib only."""
import fetch

MODELS = ["desk_lamp_arm_01", "vintage_oil_lamp", "stationery_supplies", "decorative_book_set_01",
          "book_encyclopedia_set_01", "binder_notebook", "office_notepads", "potted_plant_01", "potted_plant_02",
          "fern_02", "ceramic_vase_01", "antique_ceramic_vase_01", "WoodenChair_01", "painted_wooden_chair_01",
          "tea_set_01", "planter_pot_clay"]
TEXTURES = ["black_walnut_veneer_01", "walnut_veneer_02", "white_plaster_02", "plastered_wall_04"]

if __name__ == "__main__":
    for m in MODELS:
        assert fetch.fetch_model(m, "draft").endswith(".blend"), m   # draft = 1k
        print("model", m)
    for t in TEXTURES:
        assert len(fetch.fetch_texture(t, "draft")) == 3, t
        print("texture", t)
