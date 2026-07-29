import tkinter as tk
from tkinter import ttk
import math
from datetime import datetime
import os
from pathlib import Path

# Controller support toggle
CONTROLLER_ENABLED = True
CONTROLLER_DEBUG = False  # Set to True to see button numbers when pressed

try:
    import pygame
    pygame.init()
    pygame.joystick.init()
    PYGAME_AVAILABLE = True
except ImportError:
    PYGAME_AVAILABLE = False
    print("pygame not installed - controller support disabled")
    print("Install with: pip3 install pygame")

class Xbox360Dashboard:
    def __init__(self, root):
        self.root = root
        self.root.title("GS1 Dashboard")
        
        # Make fullscreen
        self.root.attributes('-fullscreen', True)
        self.root.bind('<Escape>', lambda e: self.root.quit())
        self.root.bind('<F11>', lambda e: self.toggle_fullscreen())
        
        # Show splash screen with logo animation
        self.show_splash_screen()
        
    def toggle_fullscreen(self):
        current = self.root.attributes('-fullscreen')
        self.root.attributes('-fullscreen', not current)
    
    def show_splash_screen(self):
        """Show GS1 logo animation on startup"""
        # Create splash canvas
        splash = tk.Canvas(self.root, bg='#000000', highlightthickness=0)
        splash.pack(fill=tk.BOTH, expand=True)
        
        # Try to load logo frames
        script_dir = os.path.dirname(os.path.abspath(__file__))
        logo_frames = []
        
        for i in range(11, 61):  # frames 0011 to 0060
            frame_path = os.path.join(script_dir, f"{i:04d}.png")
            if os.path.exists(frame_path):
                try:
                    img = tk.PhotoImage(file=frame_path)
                    logo_frames.append(img)
                except:
                    pass
        
        if logo_frames:
            # Animate the logo
            self.animate_splash(splash, logo_frames, 0)
        else:
            # No frames found, skip animation
            splash.destroy()
            self.init_dashboard()
    
    def animate_splash(self, splash, frames, frame_index):
        """Animate the splash screen"""
        if frame_index < len(frames):
            # Clear and draw current frame
            splash.delete("logo")
            
            width = self.root.winfo_width()
            height = self.root.winfo_height()
            
            # Center the logo
            splash.create_image(width // 2, height // 2, 
                              image=frames[frame_index], 
                              tags="logo")
            
            # Next frame after 30ms (fast animation)
            self.root.after(30, lambda: self.animate_splash(splash, frames, frame_index + 1))
        else:
            # Animation done, destroy splash and init dashboard
            splash.destroy()
            self.init_dashboard()
    
    def init_dashboard(self):
        """Initialize the dashboard after splash screen"""
        # Color scheme
        self.gs1_blue = "#4a90e2"
        self.text_color = "#ffffff"
        self.highlight_color = "#8fb339"
        self.accent_color = "#c0392b"

        # Main canvas everything gets drawn on
        self.canvas = tk.Canvas(self.root, bg="#000000", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda e: self.draw_dashboard())

        # Blade menu + carousel state
        self.blades = ["Games", "Apps", "Media", "Friends", "Settings"]
        self.current_blade = 0
        self.my_xbox_items = [
            {"type": "blade_menu", "title": "Menu", "icon": "\U0001F4C1"},
            {"type": "tray", "title": "Open Tray", "icon": "\U0001F4BF"},
            {"type": "item", "title": "Game Library", "icon": "\U0001F3AE"},
        ]
        self.current_item = 0

        # Disk state
        self.game_disks = self.load_game_disks()
        self.current_disk = None
        self.disk_inserted = False

        # Game library (built-in games + anything dropped in ~/Downloads/GameDisks)
        built_in_games = [
            {'title': 'Neon Racer', 'genre': 'Racing', 'rating': '★★★★☆',
             'status': 'Installed', 'icon': '🏎️', 'is_external': False},
            {'title': 'Digital Warfare', 'genre': 'FPS', 'rating': '★★★★☆',
             'status': 'Installed', 'icon': '🎯', 'is_external': False},
            {'title': 'Space Odyssey', 'genre': 'Adventure', 'rating': '★★★★☆',
             'status': 'Installed', 'icon': '🚀', 'is_external': False},
            {'title': 'BlockCraft', 'genre': 'Puzzle', 'rating': '★★★★☆',
             'status': 'Installed', 'icon': '🧩', 'is_external': False},
        ]
        self.game_library = built_in_games + self.load_python_games()
        self.library_active = False
        self.library_selected_index = 0

        # Controller
        self.controller = None
        if CONTROLLER_ENABLED and PYGAME_AVAILABLE:
            self.init_controller()

        # Keyboard fallback (controller support is polled separately)
        self.root.bind('<Left>', lambda e: self.navigate_library(-1, True) if self.library_active else self.move_item(-1))
        self.root.bind('<Right>', lambda e: self.navigate_library(1, True) if self.library_active else self.move_item(1))
        self.root.bind('<Up>', lambda e: self.navigate_library(-1, False) if self.library_active else self.handle_up_down(-1))
        self.root.bind('<Down>', lambda e: self.navigate_library(1, False) if self.library_active else self.handle_up_down(1))
        self.root.bind('<Return>', lambda e: self.select_library_game() if self.library_active else self.select_item())
        self.root.bind('<BackSpace>', lambda e: self.close_game_library() if self.library_active
                        else (self.eject_disk() if self.disk_inserted else None))

        # First paint, then start background loops
        self.draw_dashboard()
        self.update_time()
        self.poll_controller()

    def load_game_disks(self):
        """Load game disk images from ~/Downloads/GameDisks folder"""
        home = Path.home()
        game_disks_path = home / "Downloads" / "GameDisks"
        
        # Create folder if it doesn't exist
        game_disks_path.mkdir(parents=True, exist_ok=True)
        
        game_disks = []
        
        # Supported image formats
        image_extensions = {'.iso', '.img', '.bin', '.cue', '.nrg', '.mdf', '.ccd'}
        
        try:
            for file in game_disks_path.iterdir():
                if file.is_file() and file.suffix.lower() in image_extensions:
                    game_disks.append({
                        'name': file.stem,  # Filename without extension
                        'path': str(file),
                        'size': file.stat().st_size / (1024 * 1024 * 1024),  # Size in GB
                        'extension': file.suffix
                    })
        except Exception as e:
            print(f"Error loading game disks: {e}")
        
        if not game_disks:
            print(f"No game disks found in {game_disks_path}")
            print("Add .iso, .img, or other disk image files to ~/Downloads/GameDisks/")
        else:
            print(f"Found {len(game_disks)} game disk(s)")
        
        return game_disks
    
    def load_python_games(self):
        """Load Python game files from ~/Downloads/GameDisks folder"""
        home = Path.home()
        game_disks_path = home / "Downloads" / "GameDisks"
        
        python_games = []
        
        try:
            for file in game_disks_path.iterdir():
                if file.is_file() and file.suffix.lower() == '.py':
                    # Try to determine game genre from filename
                    name_lower = file.stem.lower()
                    if 'race' in name_lower or 'car' in name_lower:
                        genre = 'Racing'
                        icon = '🏎️'
                    elif 'war' in name_lower or 'shoot' in name_lower or 'fps' in name_lower:
                        genre = 'FPS'
                        icon = '🎯'
                    elif 'space' in name_lower or 'star' in name_lower:
                        genre = 'Adventure'
                        icon = '🚀'
                    elif 'puzzle' in name_lower:
                        genre = 'Puzzle'
                        icon = '🧩'
                    elif 'rpg' in name_lower or 'quest' in name_lower:
                        genre = 'RPG'
                        icon = '⚔️'
                    elif 'fight' in name_lower:
                        genre = 'Fighting'
                        icon = '🥊'
                    else:
                        genre = 'Action'
                        icon = '🎮'
                    
                    python_games.append({
                        'title': file.stem.replace('_', ' ').replace('game ', '').title(),
                        'genre': genre,
                        'rating': '★★★★☆',
                        'status': 'Installed',
                        'icon': icon,
                        'path': str(file),
                        'is_external': True
                    })
            
            if python_games:
                print(f"Found {len(python_games)} Python game(s) in GameDisks folder")
        except Exception as e:
            print(f"Error loading Python games: {e}")
        
        return python_games
    
    def init_controller(self):
        """Initialize Xbox controller if available"""
        try:
            if pygame.joystick.get_count() > 0:
                self.controller = pygame.joystick.Joystick(0)
                self.controller.init()
                print(f"Controller connected: {self.controller.get_name()}")
            else:
                print("No controller detected")
        except Exception as e:
            print(f"Controller init error: {e}")
    
    def poll_controller(self):
        """Poll controller input - works with any controller including 8BitDo Pro 2"""
        if not self.controller:
            return
        
        try:
            pygame.event.pump()
            
            # Debug mode - print button presses
            if CONTROLLER_DEBUG:
                num_buttons = self.controller.get_numbuttons()
                for i in range(num_buttons):
                    if self.controller.get_button(i):
                        print(f"Button {i} pressed")
                
                # Print axis values
                num_axes = self.controller.get_numaxes()
                for i in range(num_axes):
                    value = self.controller.get_axis(i)
                    if abs(value) > 0.1:
                        print(f"Axis {i}: {value:.2f}")
                
                # Print hat values
                num_hats = self.controller.get_numhats()
                for i in range(num_hats):
                    hat = self.controller.get_hat(i)
                    if hat != (0, 0):
                        print(f"Hat {i}: {hat}")
            
            # D-pad / Left stick for navigation
            hat = self.controller.get_hat(0) if self.controller.get_numhats() > 0 else (0, 0)
            axis_x = self.controller.get_axis(0) if self.controller.get_numaxes() > 0 else 0
            axis_y = self.controller.get_axis(1) if self.controller.get_numaxes() > 1 else 0
            
            # Deadzone
            deadzone = 0.5
            
            # Track if we've moved this frame to prevent double inputs
            moved = False
            
            # If game library is active, navigate within it
            if self.library_active:
                # Left/Right navigation in library
                if (hat[0] < 0 or axis_x < -deadzone) and not moved:
                    self.navigate_library(-1, horizontal=True)
                    moved = True
                    self.root.after(200)
                elif (hat[0] > 0 or axis_x > deadzone) and not moved:
                    self.navigate_library(1, horizontal=True)
                    moved = True
                    self.root.after(200)
                
                # Up/Down navigation in library
                if (hat[1] > 0 or axis_y < -deadzone) and not moved:
                    self.navigate_library(-1, horizontal=False)
                    moved = True
                    self.root.after(200)
                elif (hat[1] < 0 or axis_y > deadzone) and not moved:
                    self.navigate_library(1, horizontal=False)
                    moved = True
                    self.root.after(200)
            else:
                # Normal dashboard navigation - Left/Right for carousel
                if (hat[0] < 0 or axis_x < -deadzone) and not moved:
                    self.move_item(-1)  # Left moves carousel left (decrease index)
                    moved = True
                    self.root.after(200)
                elif (hat[0] > 0 or axis_x > deadzone) and not moved:
                    self.move_item(1)  # Right moves carousel right (increase index)
                    moved = True
                    self.root.after(200)
                
                # Up/Down for blade menu (only when on Menu item)
                if (hat[1] > 0 or axis_y < -deadzone) and not moved:
                    self.handle_up_down(-1)
                    moved = True
                    self.root.after(200)
                elif (hat[1] < 0 or axis_y > deadzone) and not moved:
                    self.handle_up_down(1)
                    moved = True
                    self.root.after(200)
            
            # Check all buttons for common mappings
            num_buttons = self.controller.get_numbuttons()
            
            # Try to detect A button (select) - usually button 0, 1, or 2
            for btn in [0, 1, 2]:
                if btn < num_buttons and self.controller.get_button(btn):
                    if not hasattr(self, '_last_select_time'):
                        self._last_select_time = 0
                    
                    import time
                    current_time = time.time()
                    if current_time - self._last_select_time > 0.3:
                        if self.library_active:
                            self.select_library_game()
                        else:
                            self.select_item()
                        self._last_select_time = current_time
                    break
            
            # B button (back) - usually button 1, 2, or 3
            for btn in [1, 2, 3]:
                if btn < num_buttons and self.controller.get_button(btn):
                    if not hasattr(self, '_last_back_time'):
                        self._last_back_time = 0
                    
                    import time
                    current_time = time.time()
                    if current_time - self._last_back_time > 0.3:
                        if self.library_active:
                            self.close_game_library()
                        elif self.disk_inserted:
                            self.eject_disk()
                        self._last_back_time = current_time
                    break
            
            # Start/Menu button to exit (usually button 7, 9, or 11)
            for btn in [7, 9, 11]:
                if btn < num_buttons and self.controller.get_button(btn):
                    self.root.quit()
                    return
                
        except Exception as e:
            print(f"Controller poll error: {e}")
        
        # Continue polling
        self.root.after(50, self.poll_controller)
    
    def draw_dashboard(self):
        self.canvas.delete("all")
        
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        
        if width < 100:
            self.root.after(100, self.draw_dashboard)
            return
        
        # Draw gradient background
        self.draw_gradient_background(width, height)
        
        # Draw user info in top right
        self.draw_user_info(width, height)
        
        # Draw blade menu on left
        self.draw_blade_menu(width, height)
        
        # Draw 3D carousel
        self.draw_carousel(width, height)
        
        # Draw avatar
        self.draw_avatar(width, height)
        
        # Draw Xbox button
        self.draw_xbox_button(width, height)
        
        # Draw button hints at bottom
        self.draw_button_hints(width, height)
    
    def draw_gradient_background(self, width, height):
        # Create gradient from blue at top to dark blue-gray at bottom
        steps = 100
        for i in range(steps):
            y1 = int(height * i / steps)
            y2 = int(height * (i + 1) / steps)
            
            # Interpolate colors (blue to dark blue-gray)
            ratio = i / steps
            r = int(74 * (1 - ratio) + 44 * ratio)
            g = int(144 * (1 - ratio) + 62 * ratio)
            b = int(226 * (1 - ratio) + 80 * ratio)
            
            color = f"#{r:02x}{g:02x}{b:02x}"
            self.canvas.create_rectangle(
                0, y1, width, y2,
                fill=color,
                outline=""
            )
        
        # Add subtle texture overlay
        for _ in range(200):
            import random
            x = random.randint(0, width)
            y = random.randint(0, height)
            size = random.randint(1, 3)
            alpha = random.randint(20, 40)
            self.canvas.create_oval(
                x, y, x + size, y + size,
                fill="#ffffff",
                outline="",
                stipple="gray25"
            )
    
    def draw_user_info(self, width, height):
        # User gamertag and score
        x = width - 180
        y = 60
        
        # Avatar thumbnail
        self.canvas.create_rectangle(
            x, y, x + 60, y + 60,
            fill="#8fb339",
            outline=self.text_color,
            width=2
        )
        self.canvas.create_text(
            x + 30, y + 30,
            text="👤",
            font=("Segoe UI", 32),
            fill=self.text_color
        )
        
        # Gamertag
        self.canvas.create_text(
            x - 20, y + 10,
            text="AL",
            font=("Segoe UI", 20, "bold"),
            fill=self.text_color,
            anchor="e"
        )
        
        # Gamerscore
        self.canvas.create_text(
            x - 20, y + 35,
            text="1245",
            font=("Segoe UI", 16),
            fill=self.text_color,
            anchor="e"
        )
        self.canvas.create_text(
            x - 20, y + 50,
            text="G",
            font=("Segoe UI", 12),
            fill=self.gs1_blue,
            anchor="e"
        )
    
    def draw_blade_menu(self, width, height):
        blade_width = 350
        blade_height = 500
        x = 80
        y = height // 2 - blade_height // 2
        
        # Draw semi-transparent blade background
        for i, blade in enumerate(self.blades):
            blade_y = y + i * 60
            is_selected = (i == self.current_blade)
            
            # Blade background
            if is_selected:
                self.canvas.create_rectangle(
                    x - 10, blade_y - 5,
                    x + blade_width, blade_y + 50,
                    fill="#ffffff",
                    outline="",
                    stipple="gray50"
                )
            
            # Blade text
            font_size = 28 if is_selected else 22
            font_weight = "bold" if is_selected else "normal"
            text_color = self.text_color if is_selected else "#c0c0c0"
            
            self.canvas.create_text(
                x + 20, blade_y + 20,
                text=blade,
                font=("Segoe UI", font_size, font_weight),
                fill=text_color,
                anchor="w"
            )
            
            # Selection indicator
            if is_selected:
                self.canvas.create_rectangle(
                    x - 10, blade_y,
                    x - 5, blade_y + 40,
                    fill=self.gs1_blue,
                    outline=""
                )
    
    def draw_carousel(self, width, height):
        # 3D carousel effect - draw from back to front for proper layering
        center_x = width // 2 - 50  # Moved left to keep items on screen
        center_y = height // 2 - 50
        
        num_items = len(self.my_xbox_items)
        
        # Create list of items with their z-depth for sorting
        items_to_draw = []
        for i in range(num_items):
            angle = (i - self.current_item) * (math.pi / 3.5)
            z = math.sin(angle) * 400
            items_to_draw.append((i, z, angle))
        
        # Sort by z-depth (back to front)
        items_to_draw.sort(key=lambda x: x[1])
        
        for i, z, angle in items_to_draw:
            # Perspective calculation
            x = center_x + math.cos(angle) * 280  # Reduced spread
            
            # Scale based on distance
            scale = 0.6 + (1.0 - abs(math.sin(angle))) * 0.4
            
            item_width = int(280 * scale)
            item_height = int(220 * scale)
            
            y = center_y - item_height // 2
            
            # Calculate opacity based on position
            is_center = (i == self.current_item)
            
            # Only draw items that are somewhat visible
            if abs(angle) < math.pi * 0.6:
                # Draw card with glass effect
                if is_center:
                    # Highlight selected item with white border
                    self.canvas.create_rectangle(
                        x - 15, y - 15,
                        x + item_width + 15, y + item_height + 15,
                        fill="",
                        outline="#ffffff",
                        width=5
                    )
                
                # Card background
                card_color = "#7fb038" if is_center else "#6a9030"
                self.canvas.create_rectangle(
                    x, y,
                    x + item_width, y + item_height,
                    fill=card_color,
                    outline=self.text_color if is_center else "#5a8028",
                    width=2
                )
                
                # Icon
                icon_size = int(60 * scale) if is_center else int(50 * scale)
                self.canvas.create_text(
                    x + item_width // 2, y + item_height // 2 - 20,
                    text=self.my_xbox_items[i]["icon"],
                    font=("Segoe UI", icon_size),
                    fill=self.text_color
                )
                
                # Title
                title_size = int(20 * scale) if is_center else int(16 * scale)
                self.canvas.create_text(
                    x + item_width // 2, y + item_height - 30,
                    text=self.my_xbox_items[i]["title"],
                    font=("Segoe UI", title_size, "bold"),
                    fill=self.text_color
                )
                
                # Page indicator for center item only
                if is_center:
                    self.canvas.create_text(
                        x + 20, y + item_height - 15,
                        text=f"{self.current_item + 1} of {num_items}",
                        font=("Segoe UI", 12),
                        fill="#e0e0e0",
                        anchor="w"
                    )
    
    def draw_avatar(self, width, height):
        # Draw simplified avatar figure - positioned below carousel
        avatar_x = width // 2 - 100  # Adjusted to align better with carousel
        avatar_y = height // 2 + 180
        
        # Head
        self.canvas.create_oval(
            avatar_x - 25, avatar_y - 60,
            avatar_x + 25, avatar_y - 10,
            fill="#d4a373",
            outline="#8b6f47",
            width=2
        )
        
        # Body (shirt)
        self.canvas.create_polygon(
            avatar_x - 30, avatar_y - 10,
            avatar_x + 30, avatar_y - 10,
            avatar_x + 40, avatar_y + 60,
            avatar_x - 40, avatar_y + 60,
            fill="#4a90e2",
            outline="#2e5c8a",
            width=2
        )
        
        # Arms
        self.canvas.create_rectangle(
            avatar_x - 50, avatar_y - 5,
            avatar_x - 30, avatar_y + 40,
            fill="#4a90e2",
            outline="#2e5c8a",
            width=2
        )
        self.canvas.create_rectangle(
            avatar_x + 30, avatar_y - 5,
            avatar_x + 50, avatar_y + 40,
            fill="#4a90e2",
            outline="#2e5c8a",
            width=2
        )
        
        # Legs
        self.canvas.create_rectangle(
            avatar_x - 30, avatar_y + 60,
            avatar_x - 10, avatar_y + 120,
            fill="#2c3e50",
            outline="#1a252f",
            width=2
        )
        self.canvas.create_rectangle(
            avatar_x + 10, avatar_y + 60,
            avatar_x + 30, avatar_y + 120,
            fill="#2c3e50",
            outline="#1a252f",
            width=2
        )
    
    def draw_xbox_button(self, width, height):
        # Xbox button in bottom right
        x = width - 100
        y = height - 100
        
        # Circle
        self.canvas.create_oval(
            x - 40, y - 40,
            x + 40, y + 40,
            fill="#2c3e50",
            outline=self.gs1_blue,
            width=3
        )
        
        # X
        self.canvas.create_text(
            x, y,
            text="✕",
            font=("Segoe UI", 40, "bold"),
            fill=self.gs1_blue
        )
    
    def draw_button_hints(self, width, height):
        # Bottom left button hints
        y = height - 50
        
        hints = [
            ("A", "Select"),
            ("B", "Back"),
        ]
        
        x = 100
        for button_letter, action in hints:
            # Button circle
            self.canvas.create_oval(
                x - 15, y - 15,
                x + 15, y + 15,
                fill=self.gs1_blue,
                outline=self.text_color,
                width=2
            )
            self.canvas.create_text(
                x, y,
                text=button_letter,
                font=("Segoe UI", 16, "bold"),
                fill="#000000"
            )
            
            # Action text
            self.canvas.create_text(
                x + 30, y,
                text=action,
                font=("Segoe UI", 14),
                fill=self.text_color,
                anchor="w"
            )
            
            x += 130
    
    def move_blade(self, direction):
        self.current_blade = (self.current_blade + direction) % len(self.blades)
        self.draw_dashboard()
    
    def handle_up_down(self, direction):
        """Up/Down moves blade menu when on Menu item, otherwise does nothing"""
        if self.current_item == 0:  # On the blade menu selector
            self.move_blade(direction)
    
    def move_item(self, direction):
        self.current_item = (self.current_item + direction) % len(self.my_xbox_items)
        self.draw_dashboard()
    
    def select_item(self):
        selected = self.my_xbox_items[self.current_item]
        
        if selected['type'] == 'blade_menu':
            # Jump to the selected blade's content
            # For now, just move right to first actual item
            self.move_item(1)
        elif selected['type'] == 'tray':
            # Open Tray - show available game disks
            self.show_disk_selection()
        elif selected['title'] == 'Game Library':
            # Show game library
            self.show_game_library()
        else:
            print(f"Selected: {selected['title']}")
            self.show_notification(f"Opening {selected['title']}...")
    
    def show_notification(self, message):
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        
        # Semi-transparent overlay
        overlay = self.canvas.create_rectangle(
            0, 0, width, height,
            fill="#000000",
            stipple="gray50",
            tags="notification"
        )
        
        # Notification box
        box_width = 500
        box_height = 150
        x = width // 2 - box_width // 2
        y = height // 2 - box_height // 2
        
        self.canvas.create_rectangle(
            x, y, x + box_width, y + box_height,
            fill="#2c3e50",
            outline=self.gs1_blue,
            width=3,
            tags="notification"
        )
        
        self.canvas.create_text(
            width // 2, height // 2,
            text=message,
            font=("Segoe UI", 24, "bold"),
            fill=self.text_color,
            tags="notification"
        )
        
        # Remove notification after 2 seconds
        self.root.after(2000, lambda: self.canvas.delete("notification"))
        self.root.after(2000, self.draw_dashboard)
    
    def show_disk_selection(self):
        """Show available game disks to insert"""
        if not self.game_disks:
            self.show_notification("No game disks found!\nAdd disk images to ~/Downloads/GameDisks/")
            return
        
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        
        # Create overlay
        self.canvas.delete("disk_select")
        
        overlay = self.canvas.create_rectangle(
            0, 0, width, height,
            fill="#000000",
            stipple="gray50",
            tags="disk_select"
        )
        
        # Dialog box
        box_width = 700
        box_height = 500
        x = width // 2 - box_width // 2
        y = height // 2 - box_height // 2
        
        self.canvas.create_rectangle(
            x, y, x + box_width, y + box_height,
            fill="#2c3e50",
            outline=self.gs1_blue,
            width=3,
            tags="disk_select"
        )
        
        # Title
        self.canvas.create_text(
            width // 2, y + 40,
            text="SELECT GAME DISK",
            font=("Segoe UI", 24, "bold"),
            fill=self.gs1_blue,
            tags="disk_select"
        )
        
        # List disks
        disk_y = y + 100
        for i, disk in enumerate(self.game_disks):
            disk_text = f"{i+1}. {disk['name']}"
            size_text = f"({disk['size']:.2f} GB)"
            
            # Create clickable area
            text_id = self.canvas.create_text(
                x + 50, disk_y,
                text=f"{disk_text} {size_text}",
                font=("Segoe UI", 16),
                fill=self.text_color,
                anchor="w",
                tags="disk_select"
            )
            
            # Make clickable
            self.canvas.tag_bind(text_id, "<Button-1>", 
                               lambda e, d=disk: self.insert_disk(d))
            
            disk_y += 50
        
        # Cancel button
        cancel_btn = self.canvas.create_rectangle(
            x + box_width - 150, y + box_height - 70,
            x + box_width - 30, y + box_height - 30,
            fill=self.accent_color,
            outline=self.text_color,
            width=2,
            tags="disk_select"
        )
        
        cancel_text = self.canvas.create_text(
            x + box_width - 90, y + box_height - 50,
            text="Cancel",
            font=("Segoe UI", 14, "bold"),
            fill=self.text_color,
            tags="disk_select"
        )
        
        self.canvas.tag_bind(cancel_btn, "<Button-1>", 
                           lambda e: self.cancel_disk_selection())
        self.canvas.tag_bind(cancel_text, "<Button-1>", 
                           lambda e: self.cancel_disk_selection())
    
    def cancel_disk_selection(self):
        self.canvas.delete("disk_select")
        self.draw_dashboard()
    
    def insert_disk(self, disk):
        """Insert a game disk"""
        self.canvas.delete("disk_select")
        self.current_disk = disk
        self.disk_inserted = True
        self.show_notification(f"Inserting disk:\n{disk['name']}...")
        
        # After notification, show launch option
        self.root.after(2500, self.show_launch_dialog)
    
    def show_launch_dialog(self):
        """Show dialog to launch the inserted disk"""
        if not self.current_disk:
            return
        
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        
        self.canvas.delete("launch_dialog")
        
        overlay = self.canvas.create_rectangle(
            0, 0, width, height,
            fill="#000000",
            stipple="gray50",
            tags="launch_dialog"
        )
        
        box_width = 600
        box_height = 300
        x = width // 2 - box_width // 2
        y = height // 2 - box_height // 2
        
        self.canvas.create_rectangle(
            x, y, x + box_width, y + box_height,
            fill="#2c3e50",
            outline=self.gs1_blue,
            width=3,
            tags="launch_dialog"
        )
        
        # Disk info
        self.canvas.create_text(
            width // 2, y + 60,
            text=f"Disk Ready: {self.current_disk['name']}",
            font=("Segoe UI", 20, "bold"),
            fill=self.text_color,
            tags="launch_dialog"
        )
        
        self.canvas.create_text(
            width // 2, y + 100,
            text=f"Size: {self.current_disk['size']:.2f} GB | Format: {self.current_disk['extension']}",
            font=("Segoe UI", 14),
            fill=self.highlight_color,
            tags="launch_dialog"
        )
        
        # Launch button
        launch_btn = self.canvas.create_rectangle(
            x + 50, y + 160,
            x + 250, y + 220,
            fill=self.gs1_blue,
            outline=self.text_color,
            width=2,
            tags="launch_dialog"
        )
        
        launch_text = self.canvas.create_text(
            x + 150, y + 190,
            text="▶ LAUNCH",
            font=("Segoe UI", 18, "bold"),
            fill="#000000",
            tags="launch_dialog"
        )
        
        # Eject button
        eject_btn = self.canvas.create_rectangle(
            x + box_width - 250, y + 160,
            x + box_width - 50, y + 220,
            fill=self.accent_color,
            outline=self.text_color,
            width=2,
            tags="launch_dialog"
        )
        
        eject_text = self.canvas.create_text(
            x + box_width - 150, y + 190,
            text="⏏ EJECT",
            font=("Segoe UI", 18, "bold"),
            fill=self.text_color,
            tags="launch_dialog"
        )
        
        # Bind clicks
        self.canvas.tag_bind(launch_btn, "<Button-1>", 
                           lambda e: self.launch_disk())
        self.canvas.tag_bind(launch_text, "<Button-1>", 
                           lambda e: self.launch_disk())
        self.canvas.tag_bind(eject_btn, "<Button-1>", 
                           lambda e: self.eject_disk())
        self.canvas.tag_bind(eject_text, "<Button-1>", 
                           lambda e: self.eject_disk())
    
    def launch_disk(self):
        """Launch the inserted disk"""
        if not self.current_disk:
            return
        
        self.canvas.delete("launch_dialog")
        
        # Try to open the disk image with default application
        try:
            import subprocess
            disk_path = self.current_disk['path']
            
            # Try to open with system default
            if os.name == 'posix':  # Linux/Mac
                subprocess.Popen(['xdg-open', disk_path])
            elif os.name == 'nt':  # Windows
                os.startfile(disk_path)
            
            self.show_notification(f"Launching {self.current_disk['name']}...")
        except Exception as e:
            self.show_notification(f"Error launching disk:\n{str(e)}")
        
        self.root.after(2500, self.draw_dashboard)
    
    def eject_disk(self):
        """Eject the current disk"""
        self.canvas.delete("launch_dialog")
        
        if self.current_disk:
            self.show_notification(f"Ejecting {self.current_disk['name']}...")
            self.current_disk = None
            self.disk_inserted = False
        
        self.root.after(2500, self.draw_dashboard)
    
    def show_game_library(self):
        """Show the game library with all installed games - controller navigatable"""
        self.library_active = True
        self.library_selected_index = 0
        self.draw_game_library()
    
    def draw_game_library(self):
        """Draw the game library interface"""
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        
        self.canvas.delete("game_library")
        
        # Semi-transparent overlay
        overlay = self.canvas.create_rectangle(
            0, 0, width, height,
            fill="#000000",
            stipple="gray50",
            tags="game_library"
        )
        
        # Main library box
        box_width = 900
        box_height = 600
        x = width // 2 - box_width // 2
        y = height // 2 - box_height // 2
        
        self.canvas.create_rectangle(
            x, y, x + box_width, y + box_height,
            fill="#2c3e50",
            outline=self.gs1_blue,
            width=3,
            tags="game_library"
        )
        
        # Title
        self.canvas.create_text(
            width // 2, y + 40,
            text="GAME LIBRARY",
            font=("Segoe UI", 28, "bold"),
            fill=self.gs1_blue,
            tags="game_library"
        )
        
        # Create scrollable game list
        game_y = y + 90
        col = 0
        row = 0
        games_per_row = 2
        
        for i, game in enumerate(self.game_library):
            game_x = x + 40 + (col * 420)
            game_card_y = game_y + (row * 110)
            
            is_selected = (i == self.library_selected_index)
            
            # Game card background
            card_color = "#3a4a5e" if is_selected else "#1a1a2e"
            outline_color = self.gs1_blue if is_selected else ("#4ecca3" if game['status'] == 'Installed' else "#555")
            outline_width = 4 if is_selected else 2
            
            card = self.canvas.create_rectangle(
                game_x, game_card_y,
                game_x + 400, game_card_y + 90,
                fill=card_color,
                outline=outline_color,
                width=outline_width,
                tags="game_library"
            )
            
            # Game icon
            self.canvas.create_text(
                game_x + 45, game_card_y + 45,
                text=game['icon'],
                font=("Segoe UI", 32),
                tags="game_library"
            )
            
            # Game info
            info_x = game_x + 90
            
            # Title
            title_color = "#ffffff" if is_selected else self.text_color
            self.canvas.create_text(
                info_x, game_card_y + 20,
                text=game['title'],
                font=("Segoe UI", 14, "bold"),
                fill=title_color,
                anchor="w",
                tags="game_library"
            )
            
            # Genre and rating
            self.canvas.create_text(
                info_x, game_card_y + 45,
                text=f"{game['genre']} | {game['rating']}",
                font=("Segoe UI", 11),
                fill=self.highlight_color,
                anchor="w",
                tags="game_library"
            )
            
            # Status
            status_color = "#4ecca3" if game['status'] == "Installed" else "#ffa07a"
            status_text = game['status']
            if game.get('is_external'):
                status_text += " (Custom)"
            
            self.canvas.create_text(
                info_x, game_card_y + 68,
                text=status_text,
                font=("Segoe UI", 10),
                fill=status_color,
                anchor="w",
                tags="game_library"
            )
            
            # Play button for installed games
            if game['status'] == 'Installed':
                play_btn = self.canvas.create_rectangle(
                    game_x + 320, game_card_y + 25,
                    game_x + 380, game_card_y + 65,
                    fill=self.gs1_blue if is_selected else "#6a9030",
                    outline=self.text_color,
                    width=1,
                    tags="game_library"
                )
                
                play_text = self.canvas.create_text(
                    game_x + 350, game_card_y + 45,
                    text="▶ Play",
                    font=("Segoe UI", 11, "bold"),
                    fill="#000000",
                    tags="game_library"
                )
                
                # Make clickable
                self.canvas.tag_bind(play_btn, "<Button-1>", 
                                   lambda e, idx=i: self.select_library_game_by_index(idx))
                self.canvas.tag_bind(play_text, "<Button-1>", 
                                   lambda e, idx=i: self.select_library_game_by_index(idx))
            
            # Move to next position
            col += 1
            if col >= games_per_row:
                col = 0
                row += 1
        
        # Controls hint
        controls_text = "Use Arrow Keys/Controller to navigate | A/Enter to Play | B/ESC to Close"
        self.canvas.create_text(
            width // 2, y + box_height - 20,
            text=controls_text,
            font=("Segoe UI", 12),
            fill=self.text_color,
            tags="game_library"
        )
    
    def navigate_library(self, direction, horizontal=True):
        """Navigate within the game library"""
        if not self.library_active:
            return
        
        games_per_row = 2
        
        if horizontal:
            # Left/Right
            self.library_selected_index += direction
        else:
            # Up/Down
            self.library_selected_index += direction * games_per_row
        
        # Wrap around
        self.library_selected_index = self.library_selected_index % len(self.game_library)
        
        self.draw_game_library()
    
    def select_library_game(self):
        """Select the currently highlighted game in library"""
        if not self.library_active or self.library_selected_index >= len(self.game_library):
            return
        
        game = self.game_library[self.library_selected_index]
        if game['status'] == 'Installed':
            self.select_library_game_by_index(self.library_selected_index)
    
    def select_library_game_by_index(self, idx):
        """Launch a game by its index"""
        if idx >= len(self.game_library):
            return
        
        game = self.game_library[idx]
        self.library_active = False
        self.launch_game_from_library(game)
    
    def close_game_library(self):
        """Close the game library view"""
        self.library_active = False
        self.canvas.delete("game_library")
        self.draw_dashboard()
    
    def launch_game_from_library(self, game):
        """Launch a game from the library"""
        self.canvas.delete("game_library")
        
        # Check if it's an external game with a path
        if game.get('is_external') and game.get('path'):
            self.show_notification(f"Launching {game['title']}...")
            self.root.after(1000, lambda: self.run_external_game(game['path']))
            return
        
        # Map game titles to their Python files (built-in games)
        game_files = {
            "Neon Racer": "game_neon_racer.py",
            "Digital Warfare": "game_digital_warfare.py",
            "Space Odyssey": "game_space_odyssey.py",
            "BlockCraft": "game_block_world.py",
        }
        
        if game['title'] in game_files:
            self.show_notification(f"Launching {game['title']}...")
            self.root.after(1000, lambda: self.run_game(game_files[game['title']]))
        else:
            self.show_notification(f"Launching {game['title']}...\n(Demo - game not yet implemented)")
            self.root.after(2500, self.draw_dashboard)
    
    def run_external_game(self, game_path):
        """Run an external Python game from GameDisks folder"""
        import subprocess
        
        try:
            # Hide the dashboard window
            self.root.withdraw()
            
            # Run the game
            subprocess.run(["/usr/bin/python3", game_path])
            
            # Show the dashboard again when game closes
            self.root.deiconify()
            self.draw_dashboard()
        except Exception as e:
            self.root.deiconify()
            self.show_notification(f"Error launching game:\n{str(e)}")
            self.root.after(2500, self.draw_dashboard)
    
    def run_game(self, game_file):
        """Run the actual game"""
        import subprocess
        import os
        
        # Get the directory where the dashboard script is located
        script_dir = os.path.dirname(os.path.abspath(__file__))
        game_path = os.path.join(script_dir, game_file)
        
        try:
            # Hide the dashboard window
            self.root.withdraw()
            
            # Run the game
            subprocess.run(["/usr/bin/python3", game_path])
            
            # Show the dashboard again when game closes
            self.root.deiconify()
            self.draw_dashboard()
        except Exception as e:
            self.root.deiconify()
            self.show_notification(f"Error launching game:\n{str(e)}")
            self.root.after(2500, self.draw_dashboard)
    
    def update_time(self):
        # Update could include time display if needed
        self.root.after(60000, self.update_time)

if __name__ == "__main__":
    root = tk.Tk()
    app = Xbox360Dashboard(root)
    root.mainloop()
