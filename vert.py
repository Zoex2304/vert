#!/usr/bin/env python3
"""
vert - Ultra-Fast Video to Audio Converter
High-performance multi-threaded video to audio conversion tool
"""

import argparse
import os
import sys
import subprocess
import shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Tuple, Optional
import threading
import time

class Colors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'

class VertConverter:
    def __init__(self, threads: int = 4, verbose: bool = False):
        self.threads = threads
        self.verbose = verbose
        self.lock = threading.Lock()
        self.success_count = 0
        self.fail_count = 0
        self.total_files = 0
        
        # Check if ffmpeg is available
        if not shutil.which('ffmpeg'):
            print(f"{Colors.FAIL}Error: ffmpeg not found. Please install ffmpeg first.{Colors.ENDC}")
            sys.exit(1)
    
    def log(self, message: str, color: str = Colors.OKBLUE):
        """Thread-safe logging"""
        if self.verbose:
            with self.lock:
                print(f"{color}{message}{Colors.ENDC}")
    
    def convert_single(
        self, 
        input_path: str, 
        output_path: str,
        bitrate: str = "192k",
        sample_rate: int = 44100,
        channels: int = 2,
        codec: str = "libmp3lame",
        quality: Optional[int] = None
    ) -> Tuple[bool, str, str]:
        """Convert single video file to audio"""
        try:
            input_file = Path(input_path)
            if not input_file.exists():
                return False, str(input_file), "File not found"
            
            output_file = Path(output_path)
            output_file.parent.mkdir(parents=True, exist_ok=True)
            
            # Build ffmpeg command
            cmd = [
                'ffmpeg',
                '-i', str(input_file),
                '-vn',  # No video
                '-acodec', codec,
                '-ar', str(sample_rate),
                '-ac', str(channels),
            ]
            
            # Add quality or bitrate
            if quality is not None:
                cmd.extend(['-q:a', str(quality)])
            else:
                cmd.extend(['-b:a', bitrate])
            
            # Overwrite and suppress output
            if not self.verbose:
                cmd.extend(['-y', '-loglevel', 'error'])
            else:
                cmd.append('-y')
            
            cmd.append(str(output_file))
            
            self.log(f"Converting: {input_file.name} -> {output_file.name}", Colors.OKCYAN)
            
            # Run conversion
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True
            )
            
            return True, str(input_file), None
            
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr if e.stderr else str(e)
            return False, str(input_file), error_msg
        except Exception as e:
            return False, str(input_file), str(e)
    
    def convert_batch(
        self,
        input_files: List[str],
        output_dir: str,
        output_format: str = "mp3",
        **kwargs
    ) -> dict:
        """Convert multiple files using thread pool"""
        self.total_files = len(input_files)
        results = {
            'success': [],
            'failed': [],
            'total': self.total_files,
            'duration': 0
        }
        
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        print(f"{Colors.HEADER}{Colors.BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{Colors.ENDC}")
        print(f"{Colors.HEADER}{Colors.BOLD}  VERT - Ultra-Fast Video Converter{Colors.ENDC}")
        print(f"{Colors.HEADER}{Colors.BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{Colors.ENDC}")
        print(f"Files: {self.total_files} | Threads: {self.threads} | Format: {output_format}")
        print(f"{Colors.HEADER}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{Colors.ENDC}\n")
        
        start_time = time.time()
        
        with ThreadPoolExecutor(max_workers=self.threads) as executor:
            futures = []
            
            for input_file in input_files:
                input_path = Path(input_file)
                output_file = output_path / f"{input_path.stem}.{output_format}"
                
                future = executor.submit(
                    self.convert_single,
                    str(input_file),
                    str(output_file),
                    **kwargs
                )
                futures.append(future)
            
            # Process results as they complete
            for future in as_completed(futures):
                success, file_path, error = future.result()
                
                if success:
                    with self.lock:
                        self.success_count += 1
                    results['success'].append(file_path)
                    print(f"{Colors.OKGREEN}✓{Colors.ENDC} [{self.success_count}/{self.total_files}] {Path(file_path).name}")
                else:
                    with self.lock:
                        self.fail_count += 1
                    results['failed'].append((file_path, error))
                    print(f"{Colors.FAIL}✗{Colors.ENDC} [{self.success_count}/{self.total_files}] {Path(file_path).name}")
                    if error and self.verbose:
                        print(f"  {Colors.WARNING}Error: {error}{Colors.ENDC}")
        
        results['duration'] = time.time() - start_time
        
        # Print summary
        print(f"\n{Colors.HEADER}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{Colors.ENDC}")
        print(f"{Colors.BOLD}Summary:{Colors.ENDC}")
        print(f"  {Colors.OKGREEN}Success: {self.success_count}{Colors.ENDC}")
        print(f"  {Colors.FAIL}Failed: {self.fail_count}{Colors.ENDC}")
        print(f"  {Colors.OKCYAN}Duration: {results['duration']:.2f}s{Colors.ENDC}")
        print(f"  {Colors.OKBLUE}Speed: {self.total_files/results['duration']:.2f} files/sec{Colors.ENDC}")
        print(f"{Colors.HEADER}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{Colors.ENDC}")
        
        return results


def find_video_files(path: str, recursive: bool = False) -> List[str]:
    """Find all video files in directory"""
    video_extensions = {'.mp4', '.mkv', '.avi', '.mov', '.flv', '.wmv', '.webm', '.m4v', '.mpg', '.mpeg'}
    files = []
    
    path_obj = Path(path)
    
    if path_obj.is_file():
        if path_obj.suffix.lower() in video_extensions:
            return [str(path_obj)]
        else:
            print(f"{Colors.WARNING}Warning: {path} is not a recognized video file{Colors.ENDC}")
            return []
    
    if path_obj.is_dir():
        pattern = '**/*' if recursive else '*'
        for ext in video_extensions:
            files.extend([str(f) for f in path_obj.glob(f'{pattern}{ext}')])
            files.extend([str(f) for f in path_obj.glob(f'{pattern}{ext.upper()}')])
    
    return sorted(files)


def main():
    parser = argparse.ArgumentParser(
        description='vert - Ultra-fast video to audio converter',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Convert single file
  vert video.mp4 output.mp3
  
  # Convert with custom bitrate
  vert video.mp4 output.mp3 -b 320k
  
  # Convert directory (all videos)
  vert videos/ output_folder/ -r
  
  # High-quality conversion with 8 threads
  vert videos/ output/ -q 0 -t 8
  
  # Convert to different format
  vert video.mp4 output.m4a -f m4a -c aac
        """
    )
    
    parser.add_argument('input', help='Input video file or directory')
    parser.add_argument('output', help='Output audio file or directory')
    
    # Format options
    parser.add_argument('-f', '--format', default='mp3', 
                       choices=['mp3', 'aac', 'm4a', 'wav', 'flac', 'ogg'],
                       help='Output format (default: mp3)')
    parser.add_argument('-c', '--codec', default='libmp3lame',
                       help='Audio codec (default: libmp3lame)')
    
    # Quality options
    parser.add_argument('-b', '--bitrate', default='192k',
                       help='Audio bitrate (e.g., 128k, 192k, 320k)')
    parser.add_argument('-q', '--quality', type=int,
                       help='VBR quality (0-9, 0=best). Overrides bitrate')
    parser.add_argument('-s', '--sample-rate', type=int, default=44100,
                       help='Sample rate in Hz (default: 44100)')
    parser.add_argument('--channels', type=int, default=2, choices=[1, 2],
                       help='Number of channels: 1=mono, 2=stereo (default: 2)')
    
    # Processing options
    parser.add_argument('-t', '--threads', type=int, default=4,
                       help='Number of worker threads (default: 4)')
    parser.add_argument('-r', '--recursive', action='store_true',
                       help='Process directories recursively')
    
    # Output options
    parser.add_argument('-v', '--verbose', action='store_true',
                       help='Verbose output')
    parser.add_argument('--version', action='version', version='vert 1.0.0')
    
    args = parser.parse_args()
    
    # Set codec based on format if not specified
    codec_map = {
        'mp3': 'libmp3lame',
        'aac': 'aac',
        'm4a': 'aac',
        'wav': 'pcm_s16le',
        'flac': 'flac',
        'ogg': 'libvorbis'
    }
    
    if args.codec == 'libmp3lame' and args.format != 'mp3':
        args.codec = codec_map.get(args.format, 'libmp3lame')
    
    # Find input files
    input_files = find_video_files(args.input, args.recursive)
    
    if not input_files:
        print(f"{Colors.FAIL}Error: No video files found in {args.input}{Colors.ENDC}")
        sys.exit(1)
    
    # Initialize converter
    converter = VertConverter(threads=args.threads, verbose=args.verbose)
    
    # Single file or batch conversion
    if len(input_files) == 1 and Path(args.output).suffix:
        # Single file conversion
        success, _, error = converter.convert_single(
            input_files[0],
            args.output,
            bitrate=args.bitrate,
            sample_rate=args.sample_rate,
            channels=args.channels,
            codec=args.codec,
            quality=args.quality
        )
        
        if success:
            print(f"{Colors.OKGREEN}✓ Conversion complete: {args.output}{Colors.ENDC}")
        else:
            print(f"{Colors.FAIL}✗ Conversion failed: {error}{Colors.ENDC}")
            sys.exit(1)
    else:
        # Batch conversion
        converter.convert_batch(
            input_files,
            args.output,
            output_format=args.format,
            bitrate=args.bitrate,
            sample_rate=args.sample_rate,
            channels=args.channels,
            codec=args.codec,
            quality=args.quality
        )


if __name__ == '__main__':
    main()