---
name: ros2-add-interface
description: Use when adding or changing a .msg/.srv/.action in chainly's warehouse_interfaces package. Covers naming, field conventions, CMake registration and rebuilding dependents.
---

# Add an interface to warehouse_interfaces

1. Create `ros2_ws/src/warehouse_interfaces/{msg,srv,action}/<CamelCase>.<ext>`.
   - Field names snake_case; units in the name or a comment (`battery_pct`, `x  # metres, map frame`).
   - Status-like strings: list the allowed values in a comment and keep them identical to chainly's
     (`backend/store/tasks.py` TRANSITIONS) when they cross the bridge.
   - Timestamps: `builtin_interfaces/Time stamp`.
   - Services return `bool ok` / `bool accepted` + `string message`.
2. Add the file to `rosidl_generate_interfaces(...)` in `CMakeLists.txt`; add any new dependency
   package to both `CMakeLists.txt` (`DEPENDENCIES`) and `package.xml` (`<depend>`).
3. Build the interfaces, then every package that uses them:
   ```
   colcon build --symlink-install --packages-up-to warehouse_interfaces
   colcon build --symlink-install --packages-above warehouse_interfaces
   ros2 interface show warehouse_interfaces/msg/<Name>
   ```
4. Changing an existing message breaks its users silently at runtime (type hash mismatch between
   old and new builds): rebuild and restart everything that publishes or subscribes to it.
5. If frontend/fleet.html reads it via rosbridge, update the page's field names too.
