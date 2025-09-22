/**
 * Movement Controls for Web Viewer
 * Provides WASD movement controls for the web-based 3D viewer
 */

export interface MovementState {
  forward: boolean;
  backward: boolean;
  left: boolean;
  right: boolean;
  up: boolean;
  down: boolean;
}

export interface MovementConfig {
  speed: number;
  mouseSensitivity: number;
  enableMouseLook: boolean;
  enableSprint: boolean;
  sprintMultiplier: number;
}

export class MovementController {
  private keys: MovementState = {
    forward: false,
    backward: false,
    left: false,
    right: false,
    up: false,
    down: false
  };

  private config: MovementConfig = {
    speed: 0.1,
    mouseSensitivity: 0.002,
    enableMouseLook: true,
    enableSprint: false,
    sprintMultiplier: 2.0
  };

  private isMouseDown = false;
  private previousMousePosition = { x: 0, y: 0 };
  private isSprintActive = false;
  private animationId: number | null = null;
  private isActive = false;

  // Callbacks for movement events
  private onMovement?: (movement: MovementState) => void;
  private onMouseLook?: (deltaX: number, deltaY: number) => void;

  constructor(config?: Partial<MovementConfig>) {
    if (config) {
      this.config = { ...this.config, ...config };
    }
  }

  /**
   * Initialize the movement controller
   */
  public initialize(): void {
    this.setupEventListeners();
    this.isActive = true;
    this.startAnimationLoop();
  }

  /**
   * Clean up the movement controller
   */
  public destroy(): void {
    this.removeEventListeners();
    this.isActive = false;
    if (this.animationId) {
      cancelAnimationFrame(this.animationId);
    }
  }

  /**
   * Set movement callback
   */
  public setMovementCallback(callback: (movement: MovementState) => void): void {
    this.onMovement = callback;
  }

  /**
   * Set mouse look callback
   */
  public setMouseLookCallback(callback: (deltaX: number, deltaY: number) => void): void {
    this.onMouseLook = callback;
  }

  /**
   * Update movement configuration
   */
  public updateConfig(newConfig: Partial<MovementConfig>): void {
    this.config = { ...this.config, ...newConfig };
  }

  /**
   * Get current movement state
   */
  public getMovementState(): MovementState {
    return { ...this.keys };
  }

  /**
   * Check if any movement key is pressed
   */
  public isMoving(): boolean {
    return Object.values(this.keys).some(key => key);
  }

  private setupEventListeners(): void {
    // Keyboard events
    window.addEventListener('keydown', this.handleKeyDown.bind(this));
    window.addEventListener('keyup', this.handleKeyUp.bind(this));

    // Mouse events for looking around
    if (this.config.enableMouseLook) {
      window.addEventListener('mousedown', this.handleMouseDown.bind(this));
      window.addEventListener('mouseup', this.handleMouseUp.bind(this));
      window.addEventListener('mousemove', this.handleMouseMove.bind(this));
      window.addEventListener('contextmenu', this.handleContextMenu.bind(this));
    }

    // Prevent default behavior for movement keys
    window.addEventListener('keydown', this.preventDefaultForMovementKeys.bind(this));
  }

  private removeEventListeners(): void {
    window.removeEventListener('keydown', this.handleKeyDown.bind(this));
    window.removeEventListener('keyup', this.handleKeyUp.bind(this));
    window.removeEventListener('mousedown', this.handleMouseDown.bind(this));
    window.removeEventListener('mouseup', this.handleMouseUp.bind(this));
    window.removeEventListener('mousemove', this.handleMouseMove.bind(this));
    window.removeEventListener('contextmenu', this.handleContextMenu.bind(this));
    window.removeEventListener('keydown', this.preventDefaultForMovementKeys.bind(this));
  }

  private handleKeyDown(event: KeyboardEvent): void {
    const key = event.key.toLowerCase();
    
    switch (key) {
      case 'w':
        this.keys.forward = true;
        break;
      case 's':
        this.keys.backward = true;
        break;
      case 'a':
        this.keys.left = true;
        break;
      case 'd':
        this.keys.right = true;
        break;
      case ' ':
        this.keys.up = true;
        break;
      case 'shift':
        this.keys.down = true;
        break;
      case 'control':
        if (this.config.enableSprint) {
          this.isSprintActive = true;
        }
        break;
    }
  }

  private handleKeyUp(event: KeyboardEvent): void {
    const key = event.key.toLowerCase();
    
    switch (key) {
      case 'w':
        this.keys.forward = false;
        break;
      case 's':
        this.keys.backward = false;
        break;
      case 'a':
        this.keys.left = false;
        break;
      case 'd':
        this.keys.right = false;
        break;
      case ' ':
        this.keys.up = false;
        break;
      case 'shift':
        this.keys.down = false;
        break;
      case 'control':
        this.isSprintActive = false;
        break;
    }
  }

  private handleMouseDown(event: MouseEvent): void {
    if (event.button === 0) { // Left mouse button
      this.isMouseDown = true;
      this.previousMousePosition = { x: event.clientX, y: event.clientY };
      // Request pointer lock for better mouse control
      if (document.body.requestPointerLock) {
        document.body.requestPointerLock();
      }
    }
  }

  private handleMouseUp(event: MouseEvent): void {
    if (event.button === 0) { // Left mouse button
      this.isMouseDown = false;
    }
  }

  private handleMouseMove(event: MouseEvent): void {
    if (!this.isMouseDown || !this.config.enableMouseLook) return;

    const deltaMove = {
      x: event.movementX || event.clientX - this.previousMousePosition.x,
      y: event.movementY || event.clientY - this.previousMousePosition.y
    };

    if (this.onMouseLook) {
      this.onMouseLook(
        deltaMove.x * this.config.mouseSensitivity,
        deltaMove.y * this.config.mouseSensitivity
      );
    }

    this.previousMousePosition = { x: event.clientX, y: event.clientY };
  }

  private handleContextMenu(event: MouseEvent): void {
    event.preventDefault();
  }

  private preventDefaultForMovementKeys(event: KeyboardEvent): void {
    const movementKeys = ['w', 'a', 's', 'd', ' '];
    if (movementKeys.includes(event.key.toLowerCase())) {
      event.preventDefault();
    }
  }

  private startAnimationLoop(): void {
    const animate = () => {
      if (!this.isActive) return;

      // Calculate current speed (including sprint)
      const currentSpeed = this.isSprintActive ? 
        this.config.speed * this.config.sprintMultiplier : 
        this.config.speed;

      // Create movement data with speed
      const movementData = {
        ...this.keys,
        speed: currentSpeed
      };

      // Call movement callback if set
      if (this.onMovement) {
        this.onMovement(movementData);
      }

      this.animationId = requestAnimationFrame(animate);
    };

    animate();
  }
}

// Default export for easy importing
export default MovementController;
